# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""A fuzzy string canonicalizer: nearest candidate by string similarity, through the `fuzzy` extra (rapidfuzz).
An ADR-019 candidate. No model and no download: it compares characters and words, so it catches aliases and typos
but has no sense of meaning, and a near-miss name ("Jane Dow") scores like a typo of an existing one.
"""
from __future__ import annotations

from collections.abc import Iterable

from pv_memory.storage.canonicalizers import Candidates, Choice, UnknownCanonicalizer

THRESHOLD = 90.0


def _words(key: str) -> str:
    return key.replace("-", " ").replace("_", " ").lower()


class FuzzyCanonicalizer:
    name = "fuzzy"

    def __init__(self, threshold: float = THRESHOLD):
        try:
            from rapidfuzz import fuzz, process  # type: ignore[import-not-found,unused-ignore]
        except ImportError as e:
            raise UnknownCanonicalizer("fuzzy", "the fuzzy canonicalizer needs rapidfuzz: install "
                                                "pv-memory[fuzzy]") from e
        self._process, self._scorer = process, fuzz.WRatio
        self.threshold = threshold

    def _nearest(self, text: str, keys: Iterable[str]) -> str | None:
        keys = sorted(keys)
        if not keys or not text.strip():
            return None
        found = self._process.extractOne(_words(text), [_words(k) for k in keys], scorer=self._scorer,
                                         score_cutoff=self.threshold)
        return keys[found[2]] if found else None

    def choose(self, subject: str, predicate: str, statement: str, candidates: Candidates) -> Choice:
        return Choice(self._nearest(subject, candidates.entities), self._nearest(predicate, candidates.predicates))
