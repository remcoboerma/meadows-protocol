"""Event names — the closed set of Socket.IO events MEADOWS contracts.

Every event name the system emits or handles is a constant here. No
string literals elsewhere. Adding an event is a protocol change.

Naming convention:
  - Client -> Server: imperative verb (authenticate, message, bot_response)
  - Server -> Client: past-tense or noun (user_typing, pattern_matched, error)
  - System -> Bot: past-tense (bot_registered, pattern_matched)

Closed set discovered in the monolith (sioserver.py + bots/base.py).
"""

from __future__ import annotations

from enum import StrEnum


class EventName(StrEnum):
    # --- Auth (client -> server) ---
    AUTHENTICATE = "authenticate"
    # --- Auth (server -> client) ---
    AUTHENTICATED = "authenticated"
    BOT_AUTHENTICATED = "bot_authenticated"
    AUTH_ERROR = "auth_error"

    # --- Chat (client <-> server) ---
    MESSAGE = "message"
    USER_TYPING = "user_typing"
    TYPING = "typing"

    # --- Group lifecycle ---
    JOINED_GROUP = "joined_group"
    LEFT_GROUP = "left_group"
    USER_JOINED = "user_joined"
    USER_LEFT = "user_left"
    MEMBERS_UPDATED = "members_updated"
    GROUP_CREATED = "group_created"
    GROUP_DELETED = "group_deleted"

    # --- Bot lifecycle ---
    REGISTER_BOT = "register_bot"
    BOT_REGISTERED = "bot_registered"
    BOT_UNREGISTERED = "bot_unregistered"
    BOT_LIST_BOTS = "bot_list_bots"
    BOT_REGISTRY_LIST = "bot_registry_list"
    BOT_COMMAND = "bot_command"
    BOT_RESPONSE = "bot_response"
    BOT_NOT_FOUND = "bot_not_found"
    RATE_LIMITED = "rate_limited"

    # --- Patterns ---
    REGISTER_PATTERN = "register_pattern"
    UNREGISTER_PATTERN = "unregister_pattern"
    PATTERN_REGISTERED = "pattern_registered"
    PATTERN_UNREGISTERED = "pattern_unregistered"
    PATTERN_MATCHED = "pattern_matched"

    # --- Reactions ---
    ADD_REACTION = "add_reaction"
    REMOVE_REACTION = "remove_reaction"
    REACTION_ADDED = "reaction_added"
    REACTION_TOGGLED = "reaction_toggled"
    REACTION_REMOVED = "reaction_removed_event"

    # --- Forms (postponed to iteration 4, declared now) ---
    FORM_SUBMISSION = "form_submission"

    # --- Fetch ---
    FETCH_MESSAGES = "fetch_messages"
    FETCH_MESSAGES_RESULT = "fetch_messages_result"

    # --- Permissions ---
    MY_PERMISSIONS = "my_permissions"

    # --- Errors ---
    ERROR = "error"


__all__ = ["EventName"]
