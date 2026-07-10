"""Reference codec — explicitly subordinated to the models.

MEADOWS-migration-intent.md section 3.1: "Een referentie-encoder mag
bestaan, maar gescheiden (bv. meadows.protocol.codec) en nooit als bron
van waarheid."

The models in envelope.py / jwt.py are the source of truth. This codec
is a convenience for Python implementations; it is NOT the spec. A
JS/Go/Rust implementer reads the models, not this file.
"""

from __future__ import annotations

from typing import Any

from meadows.protocol.envelope import Message
from meadows.protocol.jwt import JWTClaims


def message_to_wire(msg: Message) -> dict[str, Any]:
    """Serialize a Message to its on-the-wire dict form.

    Drops None values and empty containers to keep the wire form lean.
    The JSONL wire form is this dict serialized as JSON.
    """
    data = msg.model_dump(exclude_none=True)
    if not data.get("metadata"):
        data.pop("metadata", None)
    if not data.get("references"):
        data.pop("references", None)
    if not data.get("labels"):
        data.pop("labels", None)
    labels = data.get("labels")
    if labels:
        # BUSINESS RULE (MEADOWS-labeling-intent §2.2): 3-element labels
        # on the wire for backward compat; 4-element only when metadata
        # is present.  NamedTuple list() includes all fields, so we must
        # strip trailing None metadata explicitly.
        cleaned = []
        for lbl in labels:
            if lbl[3] is None:
                cleaned.append(list(lbl[:3]))
            else:
                cleaned.append(list(lbl))
        data["labels"] = cleaned
    return data


def message_from_wire(data: dict[str, Any]) -> Message:
    """Parse a wire dict into a Message.

    Tolerant of extra fields (forwards-compat with protocol additions).
    Strict on the fields the system acts on (the model validators run).
    """
    raw_labels = data.get("labels")
    if raw_labels and isinstance(raw_labels[0], list | tuple):
        data = {**data, "labels": [tuple(lbl) for lbl in raw_labels]}
    return Message.model_validate(data)


def jwt_claims_to_wire(claims: JWTClaims) -> dict[str, Any]:
    """Serialize JWTClaims to the dict that goes into a JWT payload."""
    return claims.model_dump(exclude_none=True)


def jwt_claims_from_wire(data: dict[str, Any]) -> JWTClaims:
    """Parse a JWT payload dict into JWTClaims."""
    return JWTClaims.model_validate(data)


__all__ = [
    "jwt_claims_from_wire",
    "jwt_claims_to_wire",
    "message_from_wire",
    "message_to_wire",
]
