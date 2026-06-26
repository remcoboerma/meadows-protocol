"""Permissions — the single source of truth.

The monolith had two divergent AVAILABLE_PERMISSIONS dicts
(webchat/permissions.py:1-4 vs api.py:53-56). This is the consolidation.
Adding a permission is a protocol change.
"""

from __future__ import annotations

AVAILABLE_PERMISSIONS: dict[str, str] = {
    "user-invite": "Genereer JWT voor nieuwe gebruikers",
    "bot-invite": "Genereer JWT voor nieuwe bots",
    "mention-all": "Gebruik @everyone / @all om iedereen te notificeren",
    "presence-read": "Lees presence-informatie (online-status) per groep",
}


def is_valid_permission(perm: str) -> bool:
    return perm in AVAILABLE_PERMISSIONS


def validate_permissions(permissions: list[str]) -> list[str]:
    """Return only the valid permissions from the input list."""
    return [p for p in permissions if p in AVAILABLE_PERMISSIONS]


__all__ = [
    "AVAILABLE_PERMISSIONS",
    "is_valid_permission",
    "validate_permissions",
]
