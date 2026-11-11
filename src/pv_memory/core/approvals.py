"""Content-pinned approvals, adapted from kanbanr.

An approval stores approved_rev, a hash of the approved text. Any edit lapses it;
reverting to the approved text restores it, because approvals follow content.
"""
from __future__ import annotations

import hashlib
from enum import StrEnum


class ApprovalState(StrEnum):
    APPROVED = "approved"
    LAPSED = "lapsed"
    UNAPPROVED = "unapproved"


def content_rev(text: str) -> str:
    """Stable 16-hex revision of a record's approvable text."""
    normalized = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").strip().split("\n"))
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def approval_state(text: str, approved_rev: str | None) -> ApprovalState:
    if not approved_rev:
        return ApprovalState.UNAPPROVED
    return ApprovalState.APPROVED if content_rev(text) == approved_rev else ApprovalState.LAPSED


def verdict_allowed(current_text: str, rev_shown: str) -> bool:
    """A verdict counts only for the revision the user actually saw."""
    return content_rev(current_text) == rev_shown
