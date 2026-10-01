"""MEADOWS protocol — pure declaration.

This package contains only the shape of the protocol: dataclasses/models,
constants (event names, JWT claim structure, permission catalog), and the
label triplet mechanism. It contains no behavior, no networking, no
encoder/decoder that acts as the source of truth.

The spec is the declaration, not a Python implementation of it.
A reference codec lives in `meadows.protocol.codec` and is explicitly
subordinated to the models in this package.

See MEADOWS-migration-intent.md section 3.1: "protocol bevat geen gedrag."
"""

from meadows.protocol.__about__ import __version__
from meadows.protocol.envelope import (
    Message,
    MessageKind,
    MessageType,
    QuotedMessage,
    parse_everyone,
    parse_mentions,
)
from meadows.protocol.events import EventName
from meadows.protocol.jwt import JWTRole, JWTClaims, build_claims
from meadows.protocol.labels import MAX_LABEL_METADATA_LENGTH, Label, RESERVED_ORIGINS, validate_label_metadata
from meadows.protocol.permissions import AVAILABLE_PERMISSIONS

__all__ = [
    "AVAILABLE_PERMISSIONS",
    "MAX_LABEL_METADATA_LENGTH",
    "RESERVED_ORIGINS",
    "EventName",
    "JWTClaims",
    "JWTRole",
    "Label",
    "Message",
    "MessageKind",
    "MessageType",
    "QuotedMessage",
    "__version__",
    "build_claims",
    "parse_everyone",
    "parse_mentions",
    "validate_label_metadata",
]
