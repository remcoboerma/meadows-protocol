"""Message envelope — the core declaration of the MEADOWS protocol.

The envelope is the closed set of fields the system itself acts on
(MEADOWS-migration-intent.md section 3.2). The `content` of an ordinary
chat message is opaque Markdown; the system does not parse it. Only
system-message bodies are typed, because the system must act on them.

The `kind`/`labels` field lets a sender declare "this body is of sort X"
without the system understanding the payload (section 3.5 — forms is the
first concrete use case, postponed to a later iteration).
"""

from __future__ import annotations

import re
import secrets
import time
import uuid
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator

from meadows.protocol.labels import Label


class MessageType(StrEnum):
    """Discriminator for what kind of payload a Message carries.

    The system acts on every value here. New types require a protocol
    change — do not add ad-hoc string literals.

    BUSINESS RULE (MEADOWS-labeling-intent §2.10): RPC_REQUEST and
    RPC_RESPONSE are ordinary MESSAGE events on the wire.  They flow
    through the same label-routing pipeline as chat messages.  The
    server does NOT room-broadcast them; they reach subscribers
    exclusively via label routing.
    """

    USER = "user"
    BOT = "bot"
    REACTION = "reaction"
    FORM_SUBMISSION = "form_submission"
    WEBHOOK = "webhook"
    SYSTEM = "system"
    RPC_REQUEST = "rpc_request"
    RPC_RESPONSE = "rpc_response"


class MessageKind(StrEnum):
    """Reserved label origins for system-declared body sorts.

    Extensible: a sender may attach a Label triplet with origin
    "meadows" to declare "this body is of sort X". The payload stays
    opaque. See labels.py.
    """

    INTERACTIVE_FORM = "interactive-form"


def generate_message_id() -> str:
    """Generate a sortable, collision-resistant message id.

    Format: <13-digit milliseconds>-<12 hex> (matches the monolith's
    convention so the PoC can interop with existing JSONL stores if
    needed). Sortable as strings.
    """
    timestamp_ms = int(time.time() * 1000)
    random_suffix = secrets.token_hex(6)
    return f"{timestamp_ms:013d}-{random_suffix}"


def generate_uuid() -> str:
    """Generate a UUID4 string."""
    return str(uuid.uuid4())


def now_iso() -> str:
    """ISO 8601 timestamp string for the current UTC time."""
    return time.strftime("%Y-%m-%dT%H:%M:%S.000000", time.gmtime())


class QuotedMessage(BaseModel):
    """A reference to a prior message (reply context).

    Two variants existed in the monolith (user reply vs bot reply). This
    model unifies them: `author` is the display name, `user_id` is the
    stable id, `bot_name` is set when the quoted author is a bot.
    """

    id: str
    author: str
    content: str
    timestamp: str
    bot_name: str | None = None
    user_id: str | None = None

    model_config = {"extra": "ignore"}


class Message(BaseModel):
    """The MEADOWS envelope — the frame the system contracts.

    Fields the system acts on (section 3.2):
      - id, uuid: stable identifiers
      - type: discriminator the system routes on
      - user_id, bot_name, username, group_id: routing + identity
      - timestamp: ordering
      - content: opaque payload (Markdown for chat; structured for system msgs)
      - labels: declared body-sorts (section 3.5)

    Fields the system passes through (opaque):
      - quoted_message, original_command, metadata, references, is_everyone,
        removed, emoji, target_message_id
    """

    id: str = Field(default_factory=generate_message_id)
    uuid: str = Field(default_factory=generate_uuid)
    type: MessageType
    user_id: str
    group_id: str
    content: str = ""
    timestamp: str = Field(default_factory=now_iso)

    username: str | None = None
    email: str | None = None
    bot_name: str | None = None

    original_command: str | None = None
    quoted_message: QuotedMessage | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    references: dict[str, Any] = Field(default_factory=dict)
    is_everyone: bool = False
    removed: bool = False

    emoji: str | None = None
    target_message_id: str | None = None

    labels: list[Label] = Field(default_factory=list)

    model_config = {"extra": "forbid"}

    @field_validator("labels")
    @classmethod
    def _validate_labels(cls, v: list[Label]) -> list[Label]:
        if len(v) != len({(lbl.origin, lbl.label) for lbl in v}):
            raise ValueError("duplicate (origin, label) pair in labels")
        return v


_REACTION_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF]+")
_MENTION_RE = re.compile(r"@(\w+)")
_EVERYONE_RE = re.compile(r"@(everyone|all)\b")


def parse_mentions(content: str) -> list[str]:
    """Extract @mentions from content.

    Excludes `everyone`/`all` (those are @everyone, handled separately).
    Server-side convention from the monolith (sioserver.py:468).
    """
    return [m for m in _MENTION_RE.findall(content) if m not in {"everyone", "all"}]


def parse_everyone(content: str) -> bool:
    """Return True if content mentions @everyone or @all."""
    return bool(_EVERYONE_RE.search(content))


__all__ = [
    "Label",
    "Message",
    "MessageKind",
    "MessageType",
    "QuotedMessage",
    "generate_message_id",
    "generate_uuid",
    "now_iso",
    "parse_everyone",
    "parse_mentions",
]
