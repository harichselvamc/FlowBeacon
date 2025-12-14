# ticket_store.py

from typing import Dict, List, Optional
from datetime import datetime

_tickets: Dict[int, dict] = {}
_next_id: int = 1


def create_ticket(user_id: str, subject: str, description: str, extra: Optional[dict] = None) -> dict:
    """
    Creates a new ticket and returns it.
    """
    global _next_id
    ticket_id = _next_id
    _next_id += 1

    ticket = {
        "id": ticket_id,
        "user_id": user_id,
        "subject": subject,
        "description": description,
        "extra": extra or {},
        "status": "open",
        "created_at": datetime.utcnow().isoformat() + "Z",
    }
    _tickets[ticket_id] = ticket
    return ticket


def get_ticket(ticket_id: int) -> Optional[dict]:
    return _tickets.get(ticket_id)


def list_tickets() -> List[dict]:
    return list(_tickets.values())


def update_ticket_status(ticket_id: int, status: str) -> Optional[dict]:
    ticket = _tickets.get(ticket_id)
    if not ticket:
        return None
    ticket["status"] = status
    return ticket
