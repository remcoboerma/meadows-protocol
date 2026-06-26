"""Tests for the MEADOWS protocol package.

These tests verify the protocol declaration itself — not any
implementation that uses it. They are fully self-contained: no server,
no client, no sockets.
"""

import time

import pytest

from meadows.protocol import (
    AVAILABLE_PERMISSIONS,
    EventName,
    JWTClaims,
    JWTRole,
    Label,
    Message,
    MessageKind,
    MessageType,
    RESERVED_ORIGINS,
    __version__,
)
from meadows.protocol.codec import (
    jwt_claims_from_wire,
    jwt_claims_to_wire,
    message_from_wire,
    message_to_wire,
)
from meadows.protocol.envelope import (
    generate_message_id,
    generate_uuid,
    now_iso,
    parse_everyone,
    parse_mentions,
)
from meadows.protocol.jwt import BOT_PREFIX, USER_PREFIX, build_claims
from meadows.protocol.labels import is_reserved_origin
from meadows.protocol.permissions import is_valid_permission, validate_permissions


# ---------------------------------------------------------------------------
# Package surface
# ---------------------------------------------------------------------------


class TestPackageSurface:
    def test_version_is_string(self):
        assert isinstance(__version__, str)
        assert __version__

    def test_reserved_origins_contains_meadows_and_system(self):
        assert "meadows" in RESERVED_ORIGINS
        assert "system" in RESERVED_ORIGINS

    def test_reserved_origins_is_immutable(self):
        with pytest.raises(AttributeError):
            RESERVED_ORIGINS.add("foo")  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Message envelope
# ---------------------------------------------------------------------------


class TestMessageEnvelope:
    def _make_user_message(self, **overrides) -> Message:
        defaults = {
            "type": MessageType.USER,
            "user_id": "user-alice",
            "group_id": "general",
            "content": "hello world",
        }
        defaults.update(overrides)
        return Message(**defaults)

    def test_message_generates_id_and_uuid_by_default(self):
        msg = self._make_user_message()
        assert msg.id
        assert "-" in msg.id
        assert len(msg.id) >= 14
        assert msg.uuid
        # uuid is a UUID4 string
        assert len(msg.uuid) == 36

    def test_message_generates_timestamp_by_default(self):
        msg = self._make_user_message()
        assert msg.timestamp
        assert "T" in msg.timestamp

    def test_message_type_is_str_enum(self):
        msg = self._make_user_message()
        assert msg.type == MessageType.USER
        assert msg.type == "user"

    def test_message_rejects_unknown_type(self):
        with pytest.raises(ValueError):
            self._make_user_message(type="not-a-real-type")  # type: ignore[arg-type]

    def test_message_rejects_extra_fields(self):
        with pytest.raises(ValueError):
            self._make_user_message(bogus_field="oops")

    def test_message_content_defaults_to_empty_string(self):
        msg = self._make_user_message(content="")
        assert msg.content == ""

    def test_bot_message_has_bot_name(self):
        msg = Message(
            type=MessageType.BOT,
            user_id="bot-echo",
            bot_name="echo",
            group_id="general",
            content="pong",
        )
        assert msg.bot_name == "echo"
        assert msg.type == MessageType.BOT

    def test_reaction_message_carries_emoji_and_target(self):
        msg = Message(
            type=MessageType.REACTION,
            user_id="user-alice",
            group_id="general",
            emoji="👍",
            target_message_id="12345-abcdef",
        )
        assert msg.emoji == "👍"
        assert msg.target_message_id == "12345-abcdef"

    def test_labels_field_accepts_label_triplets(self):
        lbl = Label("meadows", "interactive-form", "1.0.0")
        msg = self._make_user_message(labels=[lbl])
        assert msg.labels == [lbl]

    def test_labels_rejects_duplicate_origin_label_pairs(self):
        lbl = Label("meadows", "interactive-form", "1.0.0")
        lbl_dup = Label("meadows", "interactive-form", "2.0.0")
        with pytest.raises(ValueError, match="duplicate"):
            self._make_user_message(labels=[lbl, lbl_dup])

    def test_labels_allows_different_origins_same_label_name(self):
        lbl1 = Label("meadows", "custom", "1.0.0")
        lbl2 = Label("mybot", "custom", "1.0.0")
        msg = self._make_user_message(labels=[lbl1, lbl2])
        assert len(msg.labels) == 2

    def test_quoted_message_round_trips(self):
        from meadows.protocol.envelope import QuotedMessage

        q = QuotedMessage(
            id="12345-abc",
            author="alice",
            content="original text",
            timestamp=now_iso(),
        )
        msg = self._make_user_message(quoted_message=q)
        assert msg.quoted_message is not None
        assert msg.quoted_message.author == "alice"
        assert msg.quoted_message.bot_name is None

    def test_message_kind_enum_has_interactive_form(self):
        assert MessageKind.INTERACTIVE_FORM == "interactive-form"


# ---------------------------------------------------------------------------
# ID / timestamp generation
# ---------------------------------------------------------------------------


class TestIDGeneration:
    def test_generate_message_id_is_sortable_string(self):
        id1 = generate_message_id()
        time.sleep(0.001)
        id2 = generate_message_id()
        assert id1 < id2  # lexicographic sort == temporal sort

    def test_generate_message_id_has_random_suffix(self):
        id1 = generate_message_id()
        id2 = generate_message_id()
        assert id1 != id2

    def test_generate_uuid_is_uuid4_format(self):
        u = generate_uuid()
        parts = u.split("-")
        assert len(parts) == 5
        assert parts[0].isalnum()

    def test_now_iso_returns_iso_format(self):
        ts = now_iso()
        assert "T" in ts
        assert len(ts) >= 19


# ---------------------------------------------------------------------------
# Mentions / @everyone parsing
# ---------------------------------------------------------------------------


class TestMentionParsing:
    def test_parse_mentions_finds_single_mention(self):
        assert parse_mentions("hello @alice") == ["alice"]

    def test_parse_mentions_finds_multiple(self):
        assert set(parse_mentions("@alice hey @bob")) == {"alice", "bob"}

    def test_parse_mentions_excludes_everyone_and_all(self):
        assert parse_mentions("@everyone @all @alice") == ["alice"]

    def test_parse_mentions_returns_empty_for_no_mentions(self):
        assert parse_mentions("just a regular message") == []

    def test_parse_everyone_detects_everyone(self):
        assert parse_everyone("hey @everyone") is True

    def test_parse_everyone_detects_all(self):
        assert parse_everyone("hey @all") is True

    def test_parse_everyone_false_for_regular_mention(self):
        assert parse_everyone("hey @alice") is False

    def test_parse_everyone_word_boundary(self):
        assert parse_everyone("@everyoneishere") is False


# ---------------------------------------------------------------------------
# Event names
# ---------------------------------------------------------------------------


class TestEventNames:
    def test_event_name_is_str_enum(self):
        assert EventName.MESSAGE == "message"
        assert str(EventName.MESSAGE) == "message"

    def test_all_event_names_are_strings(self):
        for name in EventName:
            assert isinstance(name, str)
            assert name.value

    def test_closed_set_contains_core_events(self):
        assert EventName.AUTHENTICATE
        assert EventName.MESSAGE
        assert EventName.USER_TYPING
        assert EventName.PATTERN_MATCHED
        assert EventName.BOT_COMMAND
        assert EventName.BOT_RESPONSE
        assert EventName.ERROR
        assert EventName.AUTH_ERROR

    def test_no_event_name_is_empty(self):
        for name in EventName:
            assert len(name.value) > 0


# ---------------------------------------------------------------------------
# JWT claims
# ---------------------------------------------------------------------------


class TestJWTClaims:
    def test_user_claims_have_user_prefix(self):
        claims = JWTClaims(
            sub="user-alice",
            role=JWTRole.USER,
            username="alice",
            exp=time.time() + 3600,
        )
        assert claims.sub.startswith(USER_PREFIX)

    def test_bot_claims_have_bot_prefix(self):
        claims = JWTClaims(
            sub="bot-echo",
            role=JWTRole.BOT,
            bot_name="echo",
            exp=time.time() + 3600,
        )
        assert claims.sub.startswith(BOT_PREFIX)

    def test_claims_reject_missing_prefix(self):
        with pytest.raises(ValueError, match="sub must be prefixed"):
            JWTClaims(sub="alice", role=JWTRole.USER, exp=time.time() + 3600)

    def test_bot_claims_require_bot_name(self):
        with pytest.raises(ValueError, match="bot_name is required"):
            JWTClaims(sub="bot-echo", role=JWTRole.BOT, exp=time.time() + 3600)

    def test_claims_default_permissions_to_empty_list(self):
        claims = JWTClaims(
            sub="user-alice",
            role=JWTRole.USER,
            username="alice",
            exp=time.time() + 3600,
        )
        assert claims.permissions == []

    def test_claims_default_iat_to_now(self):
        before = time.time()
        claims = JWTClaims(
            sub="user-alice",
            role=JWTRole.USER,
            username="alice",
            exp=time.time() + 3600,
        )
        assert claims.iat >= before

    def test_is_bot_and_is_user_helpers(self):
        user = JWTClaims(sub="user-alice", role=JWTRole.USER, username="alice", exp=time.time() + 3600)
        bot = JWTClaims(sub="bot-echo", role=JWTRole.BOT, bot_name="echo", exp=time.time() + 3600)
        assert user.is_user() and not user.is_bot()
        assert bot.is_bot() and not bot.is_user()

    def test_name_returns_username_for_user(self):
        claims = JWTClaims(
            sub="user-alice",
            role=JWTRole.USER,
            username="alice",
            exp=time.time() + 3600,
        )
        assert claims.name() == "alice"

    def test_name_returns_bot_name_for_bot(self):
        claims = JWTClaims(
            sub="bot-echo",
            role=JWTRole.BOT,
            bot_name="echo",
            exp=time.time() + 3600,
        )
        assert claims.name() == "echo"


class TestBuildClaims:
    def test_build_user_claims(self):
        claims = build_claims(name="alice", role=JWTRole.USER)
        assert claims.sub == "user-alice"
        assert claims.username == "alice"
        assert claims.bot_name is None
        assert claims.role == JWTRole.USER

    def test_build_bot_claims(self):
        claims = build_claims(name="echo", role=JWTRole.BOT)
        assert claims.sub == "bot-echo"
        assert claims.bot_name == "echo"
        assert claims.username is None
        assert claims.role == JWTRole.BOT

    def test_build_claims_with_permissions(self):
        claims = build_claims(
            name="alice",
            role=JWTRole.USER,
            permissions=["user-invite", "mention-all"],
        )
        assert "user-invite" in claims.permissions
        assert "mention-all" in claims.permissions

    def test_build_claims_sets_exp_in_future(self):
        before = time.time()
        claims = build_claims(name="alice", role=JWTRole.USER, expires_in_seconds=7200)
        assert claims.exp >= before + 7100


# ---------------------------------------------------------------------------
# Permissions
# ---------------------------------------------------------------------------


class TestPermissions:
    def test_available_permissions_contains_core_set(self):
        assert "user-invite" in AVAILABLE_PERMISSIONS
        assert "bot-invite" in AVAILABLE_PERMISSIONS
        assert "mention-all" in AVAILABLE_PERMISSIONS
        assert "presence-read" in AVAILABLE_PERMISSIONS

    def test_is_valid_permission(self):
        assert is_valid_permission("user-invite") is True
        assert is_valid_permission("not-a-perm") is False

    def test_validate_permissions_filters_invalid(self):
        result = validate_permissions(["user-invite", "bogus", "mention-all"])
        assert result == ["user-invite", "mention-all"]

    def test_validate_permissions_empty_input(self):
        assert validate_permissions([]) == []


# ---------------------------------------------------------------------------
# Labels
# ---------------------------------------------------------------------------


class TestLabels:
    def test_label_is_triplet(self):
        lbl = Label("meadows", "interactive-form", "1.0.0")
        assert lbl.origin == "meadows"
        assert lbl.label == "interactive-form"
        assert lbl.semver == "1.0.0"

    def test_label_str_format(self):
        lbl = Label("meadows", "interactive-form", "1.0.0")
        assert str(lbl) == "meadows:interactive-form@1.0.0"

    def test_label_equality_by_origin_and_label(self):
        lbl1 = Label("meadows", "interactive-form", "1.0.0")
        lbl2 = Label("meadows", "interactive-form", "2.0.0")
        # NamedTuple equality is positional — different semver means not equal
        assert lbl1 != lbl2

    def test_is_reserved_origin(self):
        assert is_reserved_origin("meadows") is True
        assert is_reserved_origin("system") is True
        assert is_reserved_origin("mybot") is False


# ---------------------------------------------------------------------------
# Codec (reference, subordinated)
# ---------------------------------------------------------------------------


class TestCodec:
    def test_message_round_trip(self):
        msg = Message(
            type=MessageType.USER,
            user_id="user-alice",
            username="alice",
            group_id="general",
            content="hello world",
        )
        wire = message_to_wire(msg)
        assert wire["type"] == "user"
        assert wire["content"] == "hello world"

        restored = message_from_wire(wire)
        assert restored.type == MessageType.USER
        assert restored.user_id == "user-alice"
        assert restored.content == "hello world"

    def test_message_to_wire_drops_none_and_empty(self):
        msg = Message(
            type=MessageType.USER,
            user_id="user-alice",
            group_id="general",
            content="hi",
        )
        wire = message_to_wire(msg)
        assert "bot_name" not in wire  # None dropped
        assert "metadata" not in wire  # empty dict dropped
        assert "labels" not in wire  # empty list dropped

    def test_message_with_labels_round_trips(self):
        lbl = Label("meadows", "interactive-form", "1.0.0")
        msg = Message(
            type=MessageType.BOT,
            user_id="bot-echo",
            bot_name="echo",
            group_id="general",
            content="```html\n<form id='f1'></form>\n```",
            labels=[lbl],
        )
        wire = message_to_wire(msg)
        assert wire["labels"] == [["meadows", "interactive-form", "1.0.0"]]

        restored = message_from_wire(wire)
        assert restored.labels == [lbl]

    def test_message_from_wire_tolerates_extra_fields(self):
        wire = {
            "type": "user",
            "user_id": "user-alice",
            "group_id": "general",
            "content": "hi",
            "future_field": "not yet in protocol",
        }
        # extra="forbid" on the model means extras are rejected;
        # but the wire form is the wire form — a tolerant parser would
        # strip them. This test documents the strict behavior: extras
        # at the model level are rejected, which is the protocol's
        # protection against silent drift.
        with pytest.raises(ValueError):
            message_from_wire(wire)

    def test_jwt_claims_round_trip(self):
        claims = build_claims(name="alice", role=JWTRole.USER, permissions=["user-invite"])
        wire = jwt_claims_to_wire(claims)
        assert wire["sub"] == "user-alice"
        assert wire["role"] == "user"

        restored = jwt_claims_from_wire(wire)
        assert restored.sub == claims.sub
        assert restored.role == claims.role
        assert restored.permissions == claims.permissions
