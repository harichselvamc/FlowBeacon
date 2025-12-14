# main.py

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import json
import re

from state_store import get_state, set_state
import ticket_store

# 🔥 NLP imports
import spacy
from transformers import pipeline
from functools import lru_cache


app = FastAPI()

# CORS for local testing / front-end
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # 🔐 restrict in real app
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load bot flow
with open("bot_flow.json", encoding="utf-8") as f:
    BOT_FLOW = json.load(f)

NODES = BOT_FLOW["nodes"]
START_NODE = BOT_FLOW["start_node"]


class ChatRequest(BaseModel):
    user_id: str
    message: Optional[str] = ""


class TicketStatusUpdate(BaseModel):
    status: str


# ---------- NLP MODELS (spaCy + Transformers) ----------

@lru_cache(maxsize=1)
def get_spacy_nlp():
    # Make sure you've run: python -m spacy download en_core_web_sm
    return spacy.load("en_core_web_sm")


@lru_cache(maxsize=1)
def get_intent_classifier():
    # Downloads the model on first use
    return pipeline(
        "zero-shot-classification",
        model="facebook/bart-large-mnli"
    )


def render_text(text: str, vars_dict: dict) -> str:
    """
    Replace {{var}} placeholders in text using vars_dict.
    """
    def repl(match):
        key = match.group(1).strip()
        return str(vars_dict.get(key, ""))
    return re.sub(r"{{\s*(.*?)\s*}}", repl, text)


def run_condition_node(node: dict, vars_dict: dict) -> Optional[str]:
    """
    Evaluate conditions and return the next node id.
    Supports ops: 'contains', 'equals'.
    """
    for cond in node.get("conditions", []):
        var_name = cond.get("var")
        op = cond.get("op")
        value = cond.get("value", "")
        next_node = cond.get("next")

        var_val = str(vars_dict.get(var_name, "")).lower()
        cmp_val = str(value).lower()

        if op == "contains" and cmp_val in var_val:
            return next_node
        if op == "equals" and var_val == cmp_val:
            return next_node

    return node.get("default_next")


def format_node_for_client(node: dict, vars_dict: dict) -> dict:
    """
    Convert internal node to the structure the frontend expects.
    """
    out = {
        "type": node.get("type"),
        "text": render_text(node.get("text", ""), vars_dict),
    }
    if "options" in node:
        out["options"] = node["options"]
    return out


def detect_intent(user_message: str) -> Optional[str]:
    """
    NLP-based intent detection using:
      - transformers zero-shot classification
      - spaCy keyword/lemma fallback

    Returns: "pricing", "support", or None
    """
    text = (user_message or "").strip()
    if not text:
        return None

    # ----- 1) transformers zero-shot classification -----
    try:
        clf = get_intent_classifier()

        candidate_labels = [
            "pricing inquiry",
            "technical support",
            "billing support",
            "general question"
        ]

        result = clf(text, candidate_labels)
        top_label = result["labels"][0]
        top_score = result["scores"][0]

        # Map model label → internal intents
        if top_score >= 0.6:
            if "pricing" in top_label:
                return "pricing"
            if "support" in top_label:
                return "support"
    except Exception as e:
        print("Intent classifier error:", e)

    # ----- 2) spaCy fallback -----
    try:
        nlp = get_spacy_nlp()
        doc = nlp(text.lower())
        lemmas = {token.lemma_ for token in doc}

        pricing_keywords = {"price", "cost", "plan", "pricing", "subscription"}
        if lemmas.intersection(pricing_keywords):
            return "pricing"

        support_keywords = {
            "support", "help", "issue", "problem", "error", "bug",
            "bill", "billing", "invoice", "payment", "refund", "network"
        }
        if lemmas.intersection(support_keywords):
            return "support"
    except Exception as e:
        print("spaCy intent fallback error:", e)

    return None


@app.post("/chat")
async def chat(req: ChatRequest):
    user_id = req.user_id
    user_message = (req.message or "").strip()

    # Load or initialize state
    state = get_state(user_id)
    if state is None:
        state = {"current_node": START_NODE, "vars": {}}

    current_node_id = state["current_node"]
    vars_dict = state["vars"]

    # First call: show start node even if message is empty
    if not user_message and current_node_id == START_NODE and "visited_start" not in vars_dict:
        vars_dict["visited_start"] = True
        node = NODES[current_node_id]
        set_state(user_id, current_node_id, vars_dict)
        return format_node_for_client(node, vars_dict)

    node = NODES[current_node_id]
    node_type = node.get("type")

    # ---------- END NODE (with restart behavior) ----------
    if node_type == "end":
        if user_message:
            # User said something after end → restart at welcome
            new_node_id = START_NODE
            set_state(user_id, new_node_id, vars_dict)
            new_node = NODES[new_node_id]
            return format_node_for_client(new_node, vars_dict)
        else:
            return format_node_for_client(node, vars_dict)

    # ---------- MESSAGE WITH OPTIONS ----------
    if node_type == "message" and "options" in node and user_message:
        # 1) Exact match with option label
        for opt in node["options"]:
            if opt["label"].lower() == user_message.lower():
                next_id = opt["next"]
                next_node = NODES[next_id]

                # ✅ If the next node is a condition (pricing_entry / support_entry),
                #    evaluate it immediately instead of sending an empty condition node.
                if next_node.get("type") == "condition":
                    cond_next_id = run_condition_node(next_node, vars_dict)
                    if not cond_next_id:
                        return {"type": "end", "text": "Configuration error: no branch matched."}

                    cond_next_node = NODES[cond_next_id]

                    # If that branch is a create_ticket node, handle ticket creation here
                    if cond_next_node.get("type") == "create_ticket":
                        subject_tpl = cond_next_node.get("subject_template") or "Issue from chat"
                        desc_tpl = cond_next_node.get("description_template") or "{{issue}}"

                        subject = render_text(subject_tpl, vars_dict)
                        description = render_text(desc_tpl, vars_dict)

                        ticket = ticket_store.create_ticket(
                            user_id=user_id,
                            subject=subject,
                            description=description,
                            extra=vars_dict.copy()
                        )

                        vars_dict["ticket_id"] = f"T-{ticket['id']}"

                        after_ticket_id = cond_next_node.get("next")
                        if after_ticket_id:
                            after_ticket_node = NODES[after_ticket_id]
                            set_state(user_id, after_ticket_id, vars_dict)
                            return format_node_for_client(after_ticket_node, vars_dict)
                        else:
                            set_state(user_id, cond_next_id, vars_dict)
                            return format_node_for_client(cond_next_node, vars_dict)

                    # Otherwise just go to the branch node (e.g. ask_name_support or ask_issue)
                    set_state(user_id, cond_next_id, vars_dict)
                    return format_node_for_client(cond_next_node, vars_dict)

                # Normal path when next node is not a condition
                set_state(user_id, next_id, vars_dict)
                return format_node_for_client(next_node, vars_dict)

        # 2) If we're at the welcome node, use NLP (free-text "I have a billing problem")
        if current_node_id == "welcome":
            intent = detect_intent(user_message)
            if intent == "pricing":
                next_id = "pricing_entry"
                next_node = NODES[next_id]
                # same condition handling as above
                if next_node.get("type") == "condition":
                    cond_next_id = run_condition_node(next_node, vars_dict)
                    if not cond_next_id:
                        return {"type": "end", "text": "Configuration error: no branch matched."}
                    cond_next_node = NODES[cond_next_id]
                    set_state(user_id, cond_next_id, vars_dict)
                    return format_node_for_client(cond_next_node, vars_dict)
                set_state(user_id, next_id, vars_dict)
                return format_node_for_client(next_node, vars_dict)

            elif intent == "support":
                next_id = "support_entry"
                next_node = NODES[next_id]
                if next_node.get("type") == "condition":
                    cond_next_id = run_condition_node(next_node, vars_dict)
                    if not cond_next_id:
                        return {"type": "end", "text": "Configuration error: no branch matched."}
                    cond_next_node = NODES[cond_next_id]
                    set_state(user_id, cond_next_id, vars_dict)
                    return format_node_for_client(cond_next_node, vars_dict)
                set_state(user_id, next_id, vars_dict)
                return format_node_for_client(next_node, vars_dict)

        # 3) No match → repeat same node
        set_state(user_id, current_node_id, vars_dict)
        return format_node_for_client(node, vars_dict)

    # ---------- INPUT NODE ----------
    if node_type == "input":
        var_name = node.get("var")
        if var_name:
            vars_dict[var_name] = user_message

        next_id = node.get("next")
        next_node = NODES[next_id]

        # If the next node is a condition, evaluate it immediately
        if next_node.get("type") == "condition":
            cond_next_id = run_condition_node(next_node, vars_dict)
            if not cond_next_id:
                return {"type": "end", "text": "Configuration error: no branch matched."}

            cond_next_node = NODES[cond_next_id]

            # If that branch is a create_ticket node, handle it here
            if cond_next_node.get("type") == "create_ticket":
                subject_tpl = cond_next_node.get("subject_template") or "Issue from chat"
                desc_tpl = cond_next_node.get("description_template") or "{{issue}}"

                subject = render_text(subject_tpl, vars_dict)
                description = render_text(desc_tpl, vars_dict)

                ticket = ticket_store.create_ticket(
                    user_id=user_id,
                    subject=subject,
                    description=description,
                    extra=vars_dict.copy()
                )

                vars_dict["ticket_id"] = f"T-{ticket['id']}"

                # Go to the create_ticket's next node (e.g. billing_support)
                after_ticket_id = cond_next_node.get("next")
                if after_ticket_id:
                    after_ticket_node = NODES[after_ticket_id]
                    set_state(user_id, after_ticket_id, vars_dict)
                    return format_node_for_client(after_ticket_node, vars_dict)
                else:
                    set_state(user_id, cond_next_id, vars_dict)
                    return format_node_for_client(cond_next_node, vars_dict)

            # If branch is not create_ticket (e.g. a message/general), just go there
            set_state(user_id, cond_next_id, vars_dict)
            return format_node_for_client(cond_next_node, vars_dict)

        # Normal input flow (no condition right after)
        set_state(user_id, next_id, vars_dict)
        return format_node_for_client(next_node, vars_dict)

    # ---------- SET NODE ----------
    if node_type == "set":
        var_name = node.get("var")
        value = node.get("value")
        if var_name:
            vars_dict[var_name] = value
        next_id = node.get("next")
        next_node = NODES[next_id]
        set_state(user_id, next_id, vars_dict)
        return format_node_for_client(next_node, vars_dict)

    # ---------- CONDITION NODE (if reached directly) ----------
    if node_type == "condition":
        next_id = run_condition_node(node, vars_dict)
        if not next_id:
            return {"type": "end", "text": "Configuration error: no branch matched."}
        next_node = NODES[next_id]
        set_state(user_id, next_id, vars_dict)
        return format_node_for_client(next_node, vars_dict)

    # ---------- CREATE_TICKET NODE (fallback) ----------
    if node_type == "create_ticket":
        subject_tpl = node.get("subject_template") or "Issue from chat"
        desc_tpl = node.get("description_template") or "{{issue}}"

        subject = render_text(subject_tpl, vars_dict)
        description = render_text(desc_tpl, vars_dict)

        ticket = ticket_store.create_ticket(
            user_id=user_id,
            subject=subject,
            description=description,
            extra=vars_dict.copy()
        )

        vars_dict["ticket_id"] = f"T-{ticket['id']}"

        next_id = node.get("next")
        if next_id:
            next_node = NODES[next_id]
            set_state(user_id, next_id, vars_dict)
            return format_node_for_client(next_node, vars_dict)
        else:
            set_state(user_id, current_node_id, vars_dict)
            return format_node_for_client(node, vars_dict)

    # ---------- DEFAULT: FOLLOW "next" IF PRESENT ----------
    if "next" in node:
        next_id = node["next"]
        next_node = NODES[next_id]
        set_state(user_id, next_id, vars_dict)
        return format_node_for_client(next_node, vars_dict)

    # Fallback
    return {"type": "end", "text": "Thanks, goodbye!"}


# ---------- Ticket API endpoints ----------

@app.get("/tickets")
async def list_all_tickets():
    return ticket_store.list_tickets()


@app.get("/tickets/{ticket_id}")
async def get_one_ticket(ticket_id: int):
    ticket = ticket_store.get_ticket(ticket_id)
    if not ticket:
        return {"error": "Ticket not found"}
    return ticket


@app.patch("/tickets/{ticket_id}")
async def update_ticket(ticket_id: int, payload: TicketStatusUpdate):
    ticket = ticket_store.update_ticket_status(ticket_id, payload.status)
    if not ticket:
        return {"error": "Ticket not found"}
    return ticket
