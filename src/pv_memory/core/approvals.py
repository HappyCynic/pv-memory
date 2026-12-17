# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Content-pinned approvals, adapted from kanbanr.

An approval stores approved_rev, a hash of the approved text. Any edit lapses it;
reverting to the approved text restores it, because approvals follow content.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from enum import StrEnum
from typing import Any

# Fields that record an approval rather than the approved content; editing them never lapses it.
APPROVAL_FIELDS = frozenset({"status", "approved_at", "approved_by", "approved_rev"})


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


def approvable_text(record: Mapping[str, Any]) -> str:
    """The text an approval pins: the canonical record without its approval fields (at the top level and in a
    skill's `metadata`), then its body. Built from canonical fields, so a backend's reformatting never lapses it."""
    fields = {k: v for k, v in record.items() if k != "body" and k not in APPROVAL_FIELDS}
    if isinstance(meta := fields.get("metadata"), Mapping):
        fields["metadata"] = {k: v for k, v in meta.items() if k not in APPROVAL_FIELDS}
    return json.dumps(fields, sort_keys=True, ensure_ascii=False, default=str) + "\n" + str(record.get("body") or "")


INBOX_USER_FIELDS = ("sensitivity", "drafted_by", "about", "source_kind", "references")


def inbox_rev(record: Mapping[str, Any]) -> str:
    """An inbox note's review revision: its text and the fields the user owns. The `id` and `ingested` that
    pv-memory sets are left out, so pinning a note's id never makes the revision the user was shown stale."""
    fields = {k: record.get(k) for k in INBOX_USER_FIELDS if record.get(k) not in (None, "")}
    return content_rev(json.dumps(fields, sort_keys=True, ensure_ascii=False, default=str) + "\n"
                       + str(record.get("body") or ""))


def record_approval(record: Mapping[str, Any]) -> ApprovalState:
    """A record's approval: a skill's lives in its `metadata`, any other record's at the top level."""
    meta = record.get("metadata")
    holder = meta if isinstance(meta, Mapping) else record
    if holder.get("status", "approved") != "approved":
        return ApprovalState.UNAPPROVED
    rev = holder.get("approved_rev")
    return approval_state(approvable_text(record), rev if isinstance(rev, str) else None)
