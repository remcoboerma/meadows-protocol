"""JWT claim structure — the auth declaration of MEADOWS.

The system acts on these claims (sioserver.py:660-784 in the monolith).
The `sub` prefix convention (`user-`/`bot-`) is enforced here as a
validator, not left as a docstring convention.

Section 3.2: "the JWT-claimstructuur (sub-prefix user-/bot-, role,
bot_name, permissions, exp)".
"""

from __future__ import annotations

import time
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator, model_validator


class JWTRole(StrEnum):
    USER = "user"
    BOT = "bot"


USER_PREFIX = "user-"
BOT_PREFIX = "bot-"
ALGORITHM = "HS256"


class JWTClaims(BaseModel):
    """The closed set of JWT claims the system understands.

    The monolith had three divergent mint shapes (sioserver.py:268,
    sioserver.py:3060, bots/base.py:121). This model is the single
    source of truth: every mint site must produce claims that validate
    against it.
    """

    sub: str
    role: JWTRole
    exp: float
    iat: float = Field(default_factory=lambda: time.time())
    username: str | None = None
    email: str | None = None
    bot_name: str | None = None
    permissions: list[str] = Field(default_factory=list)

    model_config = {"extra": "ignore"}

    @field_validator("sub")
    @classmethod
    def _validate_sub_prefix(cls, v: str) -> str:
        if v.startswith(USER_PREFIX) or v.startswith(BOT_PREFIX):
            return v
        raise ValueError(f"sub must be prefixed with '{USER_PREFIX}' or '{BOT_PREFIX}', got: {v!r}")

    @model_validator(mode="after")
    def _validate_bot_name_for_bots(self) -> JWTClaims:
        if self.role == JWTRole.BOT and not self.bot_name:
            raise ValueError("bot_name is required when role is 'bot'")
        return self

    def is_bot(self) -> bool:
        return self.role == JWTRole.BOT

    def is_user(self) -> bool:
        return self.role == JWTRole.USER

    def name(self) -> str:
        """Display name for this identity (username or bot_name)."""
        return self.bot_name or self.username or self.sub


def build_claims(
    *,
    name: str,
    role: JWTRole,
    permissions: list[str] | None = None,
    expires_in_seconds: float = 3600.0,
    email: str | None = None,
) -> JWTClaims:
    """Construct claims with the prefix convention enforced.

    This is the canonical way to build claims — every mint site (server,
    bot, CLI) should go through this to avoid the three-divergent-shapes
    problem from the monolith.
    """
    prefix = BOT_PREFIX if role == JWTRole.BOT else USER_PREFIX
    bot_name = name if role == JWTRole.BOT else None
    username = name if role == JWTRole.USER else None
    return JWTClaims(
        sub=f"{prefix}{name}",
        role=role,
        bot_name=bot_name,
        username=username,
        email=email,
        permissions=list(permissions or []),
        exp=time.time() + expires_in_seconds,
    )


__all__ = [
    "ALGORITHM",
    "BOT_PREFIX",
    "USER_PREFIX",
    "JWTClaims",
    "JWTRole",
    "build_claims",
]
