"""Shared vocabulary for pv-memory. Mirrors schemas/records.schema.json."""
from __future__ import annotations

from enum import StrEnum


class MemoryType(StrEnum):
    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    PROCEDURAL = "procedural"
    PINNED = "pinned"
    QUARANTINE = "quarantine"
    REFERENCE = "reference"


# Each stored record type and the memory type it belongs to. Working memory is server-only state
# (memory_checkpoint, Phase 2) and has no stored record type.
MEMORY_TYPE_OF_RECORD: dict[str, MemoryType] = {
    "semantic": MemoryType.SEMANTIC,
    "episode-log": MemoryType.EPISODIC,
    "procedural": MemoryType.PROCEDURAL,
    "pinned": MemoryType.PINNED,
    "quarantine": MemoryType.QUARANTINE,
    "reference": MemoryType.REFERENCE,
}


class Cardinality(StrEnum):
    ONE = "one"
    MANY = "many"


class Attribution(StrEnum):
    USER_STATED = "user-stated"
    USER_EDITED = "user-edited"
    DERIVED = "derived"


class Review(StrEnum):
    PENDING = "pending"
    APPROVE = "approve"
    REJECT = "reject"


class Trust(StrEnum):
    FIRST_PARTY = "first-party"
    CLIENT_INFERRED = "client-inferred"
    THIRD_PARTY = "third-party"


class Tier(StrEnum):
    HOT = "hot"
    WARM = "warm"
    COLD = "cold"
    DORMANT = "dormant"


class Sensitivity(StrEnum):
    GENERAL = "general"
    PERSONAL = "personal"
    FAMILY = "family"
    HEALTH = "health"
    FINANCE = "finance"
    WORK = "work"


# A record without a sensitivity label is read as personal, so a client scoped to general items never sees it.
DEFAULT_SENSITIVITY = Sensitivity.PERSONAL


class RecallMode(StrEnum):
    CURRENT = "current"
    HISTORICAL = "historical"
    AS_OF = "as_of"


class Signal(StrEnum):
    """What a client reports after relying on recalled items (memory_feedback)."""

    USED = "used"
    CONFIRMED = "confirmed"
    CONTRADICTED = "contradicted"
    WRONG = "wrong"


class SourceKind(StrEnum):
    USER_STATED = "user_stated"
    USER_INBOX = "user_inbox"
    CLIENT_INFERRED = "client_inferred"
    EMAIL = "email"
    WEB = "web"
    DOCUMENT = "document"
    SOCIAL = "social"
    OTHER_PERSON = "other_person"
    TOOL_OUTPUT = "tool_output"


UNTRUSTED_SOURCES = frozenset(
    {SourceKind.EMAIL, SourceKind.WEB, SourceKind.DOCUMENT, SourceKind.SOCIAL, SourceKind.OTHER_PERSON, SourceKind.TOOL_OUTPUT}
)
