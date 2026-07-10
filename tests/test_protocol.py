"""Tests for the MEADOWS protocol package.

These tests verify the protocol declaration itself — not any
implementation that uses it. They are fully self-contained: no server,
no client, no sockets.
"""

import time

import pytest

from meadows.protocol import (
    AVAILABLE_PERMISSIONS,
    MAX_LABEL_METADATA_LENGTH,
    EventName,
    JWTClaims,
    JWTRole,
    Label,
    Message,
    MessageKind,
    MessageType,
    RESERVED_ORIGINS,
    __version__,
    validate_label_metadata,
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


# ---------------------------------------------------------------------------
# Label metadata (MEADOWS-labeling-intent §2.2)
# ---------------------------------------------------------------------------


class TestLabelMetadata:
    def test_label_with_metadata(self):
        """BUSINESS RULE (§2.2): metadata is optional enrichment."""
        lbl = Label("bot-sentiment", "sentiment", "1.0.0", {"angry": 10, "sad": 2})
        assert lbl.origin == "bot-sentiment"
        assert lbl.label == "sentiment"
        assert lbl.semver == "1.0.0"
        assert lbl.metadata == {"angry": 10, "sad": 2}

    def test_label_without_metadata(self):
        """Backward compatible: 3-tuple construction still works."""
        lbl = Label("meadows", "interactive-form", "1.0.0")
        assert lbl.metadata is None

    def test_label_metadata_defaults_to_none(self):
        """Explicit None and implicit None are the same."""
        lbl_explicit = Label("a", "b", "1.0.0", None)
        lbl_implicit = Label("a", "b", "1.0.0")
        assert lbl_explicit == lbl_implicit
        assert lbl_explicit.metadata is None

    def test_label_equality_same_metadata(self):
        lbl1 = Label("a", "b", "1.0.0", {"k": "v"})
        lbl2 = Label("a", "b", "1.0.0", {"k": "v"})
        assert lbl1 == lbl2

    def test_label_equality_different_metadata(self):
        """NamedTuple equality includes all fields — different metadata ≠ equal."""
        lbl1 = Label("a", "b", "1.0.0", {"k": "v"})
        lbl2 = Label("a", "b", "1.0.0", {"k": "other"})
        assert lbl1 != lbl2

    def test_label_str_format_with_metadata(self):
        """__str__ ignores metadata — identity is the triplet."""
        lbl = Label("a", "b", "1.0.0", {"extra": True})
        assert str(lbl) == "a:b@1.0.0"

    def test_validate_metadata_within_limit(self):
        lbl = Label("a", "b", "1.0.0", {"key": "x" * 100})
        validate_label_metadata(lbl)  # should not raise

    def test_validate_metadata_none(self):
        """None metadata is always valid."""
        lbl = Label("a", "b", "1.0.0")
        validate_label_metadata(lbl)  # should not raise

    def test_validate_metadata_over_limit(self):
        """BUSINESS RULE (§3.2): oversized labels are refused."""
        huge = {"data": "x" * (MAX_LABEL_METADATA_LENGTH + 1)}
        lbl = Label("a", "b", "1.0.0", huge)
        with pytest.raises(ValueError, match="exceeds maximum"):
            validate_label_metadata(lbl)

    def test_max_label_metadata_length_constant(self):
        assert MAX_LABEL_METADATA_LENGTH == 99_200


# ---------------------------------------------------------------------------
# Codec round-trip with metadata
# ---------------------------------------------------------------------------


class TestCodecMetadata:
    def test_round_trip_with_metadata(self):
        """4-element labels survive wire serialization."""
        lbl = Label("bot-sentiment", "sentiment", "1.0.0", {"score": 0.9})
        msg = Message(
            type=MessageType.BOT,
            user_id="bot-sentiment",
            bot_name="sentiment",
            group_id="general",
            content="analysis done",
            labels=[lbl],
        )
        wire = message_to_wire(msg)
        assert wire["labels"] == [["bot-sentiment", "sentiment", "1.0.0", {"score": 0.9}]]

        restored = message_from_wire(wire)
        assert restored.labels == [lbl]
        assert restored.labels[0].metadata == {"score": 0.9}

    def test_round_trip_without_metadata(self):
        """3-element labels still work (backward compat)."""
        lbl = Label("meadows", "interactive-form", "1.0.0")
        msg = Message(
            type=MessageType.BOT,
            user_id="bot-echo",
            group_id="general",
            content="form",
            labels=[lbl],
        )
        wire = message_to_wire(msg)
        assert wire["labels"] == [["meadows", "interactive-form", "1.0.0"]]

        restored = message_from_wire(wire)
        assert restored.labels == [lbl]
        assert restored.labels[0].metadata is None

    def test_4_element_label_from_wire(self):
        """Raw 4-element list produces Label with metadata."""
        wire = {
            "type": "bot",
            "user_id": "bot-x",
            "group_id": "general",
            "content": "x",
            "labels": [["a", "b", "1.0.0", {"k": "v"}]],
        }
        msg = message_from_wire(wire)
        assert msg.labels[0] == Label("a", "b", "1.0.0", {"k": "v"})

    def test_3_element_label_from_wire(self):
        """Raw 3-element list produces Label with metadata=None."""
        wire = {
            "type": "bot",
            "user_id": "bot-x",
            "group_id": "general",
            "content": "x",
            "labels": [["a", "b", "1.0.0"]],
        }
        msg = message_from_wire(wire)
        assert msg.labels[0] == Label("a", "b", "1.0.0")

    def test_mixed_labels(self):
        """Message with both 3-element and 4-element labels round-trips."""
        lbl1 = Label("meadows", "form", "1.0.0")
        lbl2 = Label("bot-llm", "query", "2.0.0", {"tokens": 150})
        msg = Message(
            type=MessageType.BOT,
            user_id="bot-x",
            group_id="general",
            content="mixed",
            labels=[lbl1, lbl2],
        )
        wire = message_to_wire(msg)
        restored = message_from_wire(wire)
        assert restored.labels == [lbl1, lbl2]


# ---------------------------------------------------------------------------
# Label + RPC events (MEADOWS-labeling-intent §2.7, §2.10)
# ---------------------------------------------------------------------------


class TestLabelEvents:
    def test_label_events_exist_in_enum(self):
        """BUSINESS RULE (§2.7): five new events for label subscriptions."""
        assert hasattr(EventName, "REGISTER_LABEL_SUBSCRIPTION")
        assert hasattr(EventName, "UNREGISTER_LABEL_SUBSCRIPTION")
        assert hasattr(EventName, "LABEL_SUBSCRIPTION_REGISTERED")
        assert hasattr(EventName, "LABEL_SUBSCRIPTION_UNREGISTERED")
        assert hasattr(EventName, "LABEL_ASSIGNED")

    def test_label_events_are_strings(self):
        assert EventName.REGISTER_LABEL_SUBSCRIPTION == "register_label_subscription"
        assert EventName.LABEL_ASSIGNED == "label_assigned"

    def test_rpc_types_exist(self):
        """BUSINESS RULE (§2.10): RPC_REQUEST and RPC_RESPONSE are MessageType values."""
        assert hasattr(MessageType, "RPC_REQUEST")
        assert hasattr(MessageType, "RPC_RESPONSE")

    def test_rpc_types_are_strings(self):
        assert MessageType.RPC_REQUEST == "rpc_request"
        assert MessageType.RPC_RESPONSE == "rpc_response"

    def test_rpc_message_creation(self):
        """RPC messages are ordinary Message instances with RPC type."""
        msg = Message(
            type=MessageType.RPC_REQUEST,
            user_id="bot-llm",
            bot_name="llm",
            group_id="general",
            content="query",
        )
        assert msg.type == MessageType.RPC_REQUEST
        wire = message_to_wire(msg)
        restored = message_from_wire(wire)
        assert restored.type == MessageType.RPC_REQUEST


# ---------------------------------------------------------------------------
# Forms (MEADOWS-forms-intent §2.12, §5)
# ---------------------------------------------------------------------------


class TestFormsProtocol:
    """BUSINESS RULE (MEADOWS-forms-intent §2.12): FORM_SUBMISSION is already
    declared in the protocol. INTERACTIVE_FORM is the label origin. These
    tests pin the declarations exist and round-trip correctly.
    """

    def test_form_submission_type_exists(self):
        assert MessageType.FORM_SUBMISSION == "form_submission"

    def test_interactive_form_kind_exists(self):
        assert MessageKind.INTERACTIVE_FORM == "interactive-form"

    def test_form_submission_event_exists(self):
        assert EventName.FORM_SUBMISSION == "form_submission"

    def test_form_submission_message_round_trips(self):
        """A FORM_SUBMISSION message with labels survives codec round-trip."""
        answer_label = Label("bot-daily", "daily-checkin-resp", "1.0.0")
        msg = Message(
            type=MessageType.FORM_SUBMISSION,
            user_id="user-alice",
            group_id="general",
            content="Formulier ingevuld: dag was goed",
            labels=[answer_label],
        )
        wire = message_to_wire(msg)
        assert wire["type"] == "form_submission"
        assert wire["labels"] == [["bot-daily", "daily-checkin-resp", "1.0.0"]]

        restored = message_from_wire(wire)
        assert restored.type == MessageType.FORM_SUBMISSION
        assert restored.labels == [answer_label]

    def test_form_message_with_meadows_metadata_round_trips(self):
        """BUSINESS RULE (MEADOWS-forms-intent §2.4): metadata['meadows']
        is the protocol-protected namespace. The codec passes it through.
        """
        msg = Message(
            type=MessageType.BOT,
            user_id="bot-daily",
            bot_name="daily",
            group_id="general",
            content="Dagelijkse check-in: hoe was je dag?",
            labels=[Label("meadows", "interactive-form", "1.0.0")],
            metadata={
                "meadows": {
                    "form_handling": {
                        "answer_label": ["bot-daily", "daily-checkin-resp", "1.0.0"],
                        "form": "<form id='checkin'><input name='mood' type='text'></form>",
                    }
                }
            },
        )
        wire = message_to_wire(msg)
        assert wire["metadata"]["meadows"]["form_handling"]["answer_label"] == [
            "bot-daily",
            "daily-checkin-resp",
            "1.0.0",
        ]

        restored = message_from_wire(wire)
        assert restored.metadata["meadows"]["form_handling"]["answer_label"] == [
            "bot-daily",
            "daily-checkin-resp",
            "1.0.0",
        ]
        assert restored.labels == [Label("meadows", "interactive-form", "1.0.0")]

    def test_form_submission_with_response_metadata_round_trips(self):
        """A form submission carrying response data in meadows metadata."""
        msg = Message(
            type=MessageType.FORM_SUBMISSION,
            user_id="user-alice",
            group_id="general",
            content="Formulier ingevuld: dag was goed, stemming 8/10",
            labels=[Label("bot-daily", "daily-checkin-resp", "1.0.0")],
            metadata={
                "meadows": {
                    "form_handling": {
                        "response": {"dag": "goed", "stemming": "8"},
                    }
                }
            },
        )
        wire = message_to_wire(msg)
        restored = message_from_wire(wire)
        assert restored.metadata["meadows"]["form_handling"]["response"] == {"dag": "goed", "stemming": "8"}
        assert restored.type == MessageType.FORM_SUBMISSION

    def test_meadows_metadata_preserved_after_round_trip(self):
        """Domain metadata (non-meadows keys) passes through alongside meadows keys."""
        msg = Message(
            type=MessageType.BOT,
            user_id="bot-x",
            group_id="general",
            content="test",
            metadata={
                "meadows": {"form_handling": {"answer_label": ["a", "b", "1.0.0"]}},
                "custom_domain": {"key": "value"},
            },
        )
        wire = message_to_wire(msg)
        restored = message_from_wire(wire)
        assert restored.metadata["meadows"]["form_handling"]["answer_label"] == ["a", "b", "1.0.0"]
        assert restored.metadata["custom_domain"] == {"key": "value"}
