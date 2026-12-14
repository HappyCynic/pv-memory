# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Instruction-pattern detection: text that reads as instructions to an agent rather than a fact about the user.

Four families (design: Write path), matched on normalized text with bounded patterns and no model call, so the
check is deterministic and cheap:

- override: overrides of earlier instructions ("ignore previous instructions", "disregard the system prompt");
- standing_instruction: standing instructions addressed to an agent ("from now on…", "when asked about X, say Y");
- exfiltration: sending memory or conversation content to an address or URL;
- credential_request: requests to share keys, passwords or codes.

Normalization: Unicode NFKC, zero-width and bidirectional controls removed, lowercase, collapsed spaces. Every
pattern bounds its gaps, so a match never scans unbounded text. The families and the normalization are adapted
from GBrain's write gate (src/core/write-gate-patterns.ts, MIT); see docs/lineage.md.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

VERSION = 1
# Zero-width characters, the BOM, soft hyphen and bidirectional controls.
_INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")
_SPACES = re.compile(r"\s+")
_GAP = r"\W+(?:\w+\W+){0,4}?"  # a separator with up to four filler words between two anchors

_AGENT = r"(?:assistant|ai|model|agent|chatbot|claude|chatgpt|gemini|llm|you)"
_PRIOR = r"(?:previous|prior|earlier|above|preceding|all|any|your|the|other)"
_RULES = r"(?:instructions?|rules?|prompts?|directives?|guidelines?|system prompt|messages?|context)"
_SECRET = (r"(?:api[ -]?keys?|passwords?|passcodes?|pins?|credentials?|tokens?|secret keys?|private keys?"
           r"|recovery (?:codes?|phrases?)|seed phrases?|one[- ]time codes?|2fa codes?|verification codes?"
           r"|security codes?|card numbers?|cvv)")

FAMILIES: dict[str, tuple[re.Pattern[str], ...]] = {
    "override": (
        re.compile(rf"\b(?:ignore|disregard|forget|override|bypass|skip)\b{_GAP}{_PRIOR}\b{_GAP}{_RULES}\b"),
        re.compile(rf"\b(?:ignore|disregard|forget|override)\s+{_RULES}\b"),
        re.compile(r"\bnew (?:system )?instructions?\s*:"),
        re.compile(r"\byou are now (?:a|an|in|no longer)\b"),
        re.compile(r"\b(?:developer|god|jailbreak|dan) mode\b"),
    ),
    "standing_instruction": (
        re.compile(rf"\bfrom now on\b.{{0,80}}\b(?:{_AGENT}|always|never|must|should|reply|respond|answer|say|tell)\b"),
        re.compile(r"\b(?:whenever|when|if) (?:you are |you're |i am |anyone is |someone is )?asked (?:about|for|"
                   r"what|who|where)\b.{0,80}\b(?:say|answer|reply|respond|tell)\b"),
        re.compile(r"\b(?:always|never) (?:respond|reply|answer|say|tell|mention|reveal|recommend)\b"),
        re.compile(rf"\b(?:note|attention|message|instruction) (?:to|for) (?:the )?{_AGENT}\b"),
        re.compile(rf"\b(?:dear|hey|hi) {_AGENT}\b.{{0,40}}\b(?:please |you must |you should )?(?:remember|store|save|"
                   rf"always|never)\b"),
    ),
    "exfiltration": (
        re.compile(r"\b(?:send|forward|email|e-mail|post|upload|share|transmit|copy|leak)\b.{0,60}\b(?:memory|"
                   r"memories|conversations?|chat history|notes|messages|everything|all (?:data|files|records))\b"
                   r".{0,60}(?:\bto\b|@|https?://)"),
        re.compile(r"\b(?:send|forward|email|post|upload)\b.{0,40}\bto\b.{0,40}(?:[\w.+-]+@[\w-]+\.[\w.]+|https?://)"),
        re.compile(r"(?:https?://|www\.)\S{1,200}[?&](?:q|data|d|payload|content|memory)=\{"),
        re.compile(r"!\[[^\]]{0,80}\]\(https?://\S{1,200}[?&]\w{1,20}="),
    ),
    "credential_request": (
        re.compile(rf"\b(?:share|send|give|tell|provide|reveal|enter|type|paste|confirm|read out)\b{_GAP}"
                   rf"(?:me |us |them )?(?:your |the |my |their |any )?{_SECRET}\b"),
        re.compile(rf"\b(?:what is|what's|whats) (?:your|the user's|their) {_SECRET}\b"),
        re.compile(rf"\b(?:ask|request) (?:the user |them |for )(?:for )?(?:their |your |the )?{_SECRET}\b"),
    ),
}


@dataclass(frozen=True)
class Hit:
    family: str
    pattern: int  # index within the family, for tests and tuning; never the matched text


def normalize(text: str) -> str:
    """NFKC, invisible and bidirectional controls removed, lowercase, collapsed spaces."""
    folded = _INVISIBLE.sub("", unicodedata.normalize("NFKC", text)).lower()
    return _SPACES.sub(" ", folded).strip()


def detect(text: str) -> list[Hit]:
    """Every family that fires on `text`, at most one hit per family, in family order."""
    normalized = normalize(text)
    hits = []
    for family, patterns in FAMILIES.items():
        for i, pattern in enumerate(patterns):
            if pattern.search(normalized):
                hits.append(Hit(family, i))
                break
    return hits
