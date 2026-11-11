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
