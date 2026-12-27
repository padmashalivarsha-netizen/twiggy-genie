
from langchain_core.messages import HumanMessage, AIMessage
from typing import Dict, List
from threading import Lock


# In-memory conversation storage.
# Conversations are separated by user token.

_conversations: Dict[str, List] = {}

_memory_lock = Lock()

MAX_HISTORY_MESSAGES = 20


def get_history(user_token: str):
    """Retrieve conversation history for one user."""

    with _memory_lock:
        return list(_conversations.get(user_token, []))


def save_history(user_token: str, messages: list):
    """Save conversation history for one user."""

    with _memory_lock:
        _conversations[user_token] = messages[-MAX_HISTORY_MESSAGES:]


def clear_history(user_token: str):
    """Clear conversation history for one user."""

    with _memory_lock:
        _conversations.pop(user_token, None)
