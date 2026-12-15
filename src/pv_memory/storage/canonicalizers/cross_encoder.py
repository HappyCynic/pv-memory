# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""A cross-encoder canonicalizer: a reranking model scores the incoming phrase against each candidate as a pair,
through the existing fastembed extra. The default canonicalizer when that extra is installed (ADR-019). Model weights download once from Hugging Face into the
model cache; claim text never leaves the host.
"""
from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

from pv_memory.storage.canonicalizers import Candidates, Choice, UnknownCanonicalizer
from pv_memory.storage.embedders import model_cache

DEFAULT_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
THRESHOLD = 0.9  # ADR-019 (2026-12-08): the most cautious setting measured


def _words(key: str) -> str:
    return key.replace("-", " ").replace("_", " ")


class CrossEncoderCanonicalizer:
    def __init__(self, model: str = DEFAULT_MODEL, threshold: float = THRESHOLD, runtime: Any | None = None):
        if runtime is None:
            try:
                from fastembed.rerank.cross_encoder import TextCrossEncoder  # type: ignore[import-not-found,unused-ignore]
            except ImportError as e:
                raise UnknownCanonicalizer("cross_encoder", "the cross-encoder canonicalizer needs fastembed: "
                                                            "install pv-memory[fastembed]") from e
            runtime = TextCrossEncoder(model_name=model, cache_dir=model_cache())
        self.runtime = runtime
        self.threshold = threshold
        self.name = f"cross_encoder:{model}"

    def _nearest(self, text: str, keys: Iterable[str]) -> str | None:
        keys = sorted(keys)
        if not keys or not text.strip():
            return None
        scores = [1 / (1 + math.exp(-float(s))) for s in self.runtime.rerank(text, [_words(k) for k in keys])]
        best = max(range(len(keys)), key=lambda i: scores[i])
        return keys[best] if scores[best] >= self.threshold else None

    def choose(self, subject: str, predicate: str, statement: str, candidates: Candidates) -> Choice:
        return Choice(self._nearest(subject, candidates.entities), self._nearest(predicate, candidates.predicates))
