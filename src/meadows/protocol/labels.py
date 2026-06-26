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
"""

from __future__ import annotations

from typing import NamedTuple


RESERVED_ORIGINS: frozenset[str] = frozenset({"meadows", "system"})


class Label(NamedTuple):
    """A declared body-sort.

    Example:
        Label("meadows", "interactive-form", "1.0.0")

    Equality is by (origin, label) — semver is the version of that
    contract, not part of the identity.
    """

    origin: str
    label: str
    semver: str

    def __str__(self) -> str:
        return f"{self.origin}:{self.label}@{self.semver}"


def is_reserved_origin(origin: str) -> bool:
    return origin in RESERVED_ORIGINS


__all__ = [
    "RESERVED_ORIGINS",
    "Label",
    "is_reserved_origin",
]
