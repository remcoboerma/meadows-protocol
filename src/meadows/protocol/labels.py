"""Labels — the triplet mechanism for declaring body sorts.

Section 3.5 of the migration intent: a sender declares "this body is of
sort X" via a label triplet. The payload stays opaque. The system
contracts only the signaling mechanism, not a catalog of payload schemas.

The triplet: (origin, label, semver).
  - origin: who declares this label. Reserved: "meadows", "system".
    Other origins (bot names, UI names) added later — that's the
    extensibility path for bots/UIs to ship their own labels.
  - label: the sort name, e.g. "interactive-form".
  - semver: version of this label's contract (so a bot can evolve its
    labels without breaking consumers).

This is the generalization of the forms question. Forms is the first
concrete use case (Label("meadows", "interactive-form", "1.0.0")),
postponed to iteration 4.

BUSINESS RULE (MEADOWS-labeling-intent §2.2): the Label is extended
with an optional metadata field for out-of-band enrichment (sentiment
scores, vectors, entities).  Metadata is NOT part of the dedup-key.
The dedup-key is (origin, label, semver, message_id).  If you want
different metadata, bump the semver.
"""

from __future__ import annotations

import json
from typing import Any, NamedTuple


RESERVED_ORIGINS: frozenset[str] = frozenset({"meadows", "system"})

# BUSINESS RULE (MEADOWS-labeling-intent §2.2): max metadata size is
# 99.200 characters (~97 KB).  Calculated as: 4096 floats as JSON array
# (94.209 chars) + label triplet worst-case (105 chars) + LABEL_ASSIGNED
# event overhead (120 chars) + 5% buffer.  Fits within Socket.IO's
# default maxHttpBufferSize of 1 MB.
MAX_LABEL_METADATA_LENGTH: int = 99_200


class Label(NamedTuple):
    """A declared body-sort.

    BUSINESS RULE (MEADOWS-labeling-intent §2.2): metadata is optional
    enrichment, not identity.  Two labels with the same (origin, label,
    semver) but different metadata are duplicates.  If you need different
    metadata, bump the semver.

    Wire format: ``["origin", "label", "1.0.0"]`` (backward compat) or
    ``["origin", "label", "1.0.0", {"key": "val"}]``.

    Example:
        Label("meadows", "interactive-form", "1.0.0")
        Label("bot-sentiment", "sentiment", "1.0.0", {"angry": 10, "sad": 2})
    """

    origin: str
    label: str
    semver: str
    metadata: dict[str, Any] | None = None

    def __str__(self) -> str:
        return f"{self.origin}:{self.label}@{self.semver}"


def is_reserved_origin(origin: str) -> bool:
    return origin in RESERVED_ORIGINS


def validate_label_metadata(label: Label) -> None:
    """Raise ``ValueError`` if label metadata exceeds the protocol limit.

    BUSINESS RULE (MEADOWS-labeling-intent §3.2): oversized labels are
    refused with an error event.  This prevents one label from eating
    the Socket.IO buffer.
    """
    if label.metadata is None:
        return
    size = len(json.dumps(label.metadata))
    if size > MAX_LABEL_METADATA_LENGTH:
        raise ValueError(
            f"Label metadata size ({size} chars) exceeds maximum "
            f"({MAX_LABEL_METADATA_LENGTH} chars) for label {label}"
        )


__all__ = [
    "MAX_LABEL_METADATA_LENGTH",
    "RESERVED_ORIGINS",
    "Label",
    "is_reserved_origin",
    "validate_label_metadata",
]
