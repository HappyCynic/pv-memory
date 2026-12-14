# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

from pv_memory.core.approvals import ApprovalState, approval_state, content_rev, verdict_allowed

TEXT = "Never book flights with overnight layovers"


def test_approvals__content_pinned__edit_lapses_approval():
    rev = content_rev(TEXT)
    assert approval_state(TEXT + " unless cheaper", rev) is ApprovalState.LAPSED


def test_approvals__content_pinned__revert_restores_approval():
    rev = content_rev(TEXT)
    edited = TEXT + " unless cheaper"
    assert approval_state(edited, rev) is ApprovalState.LAPSED
    assert approval_state(TEXT, rev) is ApprovalState.APPROVED


def test_approvals__content_pinned__whitespace_only_change_keeps_approval():
    assert approval_state(TEXT + "  \r\n", content_rev(TEXT)) is ApprovalState.APPROVED


def test_approvals__verdict__refused_when_item_changed_since_shown():
    shown = content_rev(TEXT)
    assert verdict_allowed(TEXT, shown)
    assert not verdict_allowed(TEXT + "!", shown)
