# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""An embedding canonicalizer: nearest candidate by cosine similarity, through the fastembed extra (ADR-019 candidate).

Subjects are compared with entity ids read as words (jane-doe as "jane doe"), predicates with predicate keys read as
words (lives_in as "lives in"). A candidate is chosen only above the threshold; otherwise the answer is "new". Model
weights download once; claim text never leaves the host.
"""
from __future__ import annotations

from collections.abc import Iterable

from pv_memory.storage.canonicalizers import Candidates, Choice
from pv_memory.storage.index import Embedder

THRESHOLD = 0.85


def _words(key: str) -> str:
    return key.replace("-", " ").replace("_", " ")


class EmbeddingCanonicalizer:
    def __init__(self, embedder: Embedder, threshold: float = THRESHOLD):
        self.embedder = embedder
        self.threshold = threshold
        self.name = f"embedding:{embedder.name}"

    def _nearest(self, text: str, keys: Iterable[str]) -> str | None:
        keys = sorted(keys)
        if not keys or not text.strip():
            return None
        query = self.embedder.embed_documents([text])[0]
        vectors = self.embedder.embed_documents([_words(k) for k in keys])
        best, score = None, self.threshold
        for key, vector in zip(keys, vectors, strict=True):
            similarity = sum(a * b for a, b in zip(query, vector, strict=True))
            if similarity >= score:
                best, score = key, similarity
        return best

    def choose(self, subject: str, predicate: str, statement: str, candidates: Candidates) -> Choice:
        return Choice(self._nearest(_words(subject), candidates.entities),
                      self._nearest(_words(predicate), candidates.predicates))
