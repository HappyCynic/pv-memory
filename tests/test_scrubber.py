# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

from pv_memory.core.scrubber import find_secrets


def test_scrubber__api_key_flagged():
    findings = find_secrets("my key is sk-" + "a" * 40)
    assert [f.kind for f in findings] == ["api_key"]


def test_scrubber__card_number_flagged_by_luhn():
    assert any(f.kind == "card_number" for f in find_secrets("card 4111 1111 1111 1111"))


def test_scrubber__benign_text_passes():
    assert find_secrets("Jane works at Acme Corp and prefers aisle seats on flights over 3 hours") == []
