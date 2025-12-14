# state_store.py

# Very simple in-memory store.
# For production, replace with Redis or a database.

_user_states = {}


def get_state(user_id: str):
    """
    Returns a dict with:
    {
      "current_node": "node_id",
      "vars": { ... }
    }
    or None if new user.
    """
    return _user_states.get(user_id)


def set_state(user_id: str, current_node: str, vars_dict: dict):
    _user_states[user_id] = {
        "current_node": current_node,
        "vars": vars_dict,
    }
