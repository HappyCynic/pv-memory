# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Embedders, one module per runtime. Core reaches them only through `open_embedder`; with `none`, recall finds
candidates by full-text search and entity links only. ADR-004 picks the default embedder and model.

Every embedder here runs on the server host. One that sends text elsewhere needs the user's approval before it is
added (CLAUDE.md).
"""
from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from pv_memory.storage.index import Embedder

EMBEDDERS = ("none", "fastembed")
DEFAULT_EMBEDDER = "none"
EXTRAS = {"fastembed": "pv-memory[fastembed]"}

_BGE_QUERY = "Represent this sentence for searching relevant passages: "
# Instruction prefixes a model expects, as (query, document). They belong to the model, so every runtime applies them.
PREFIXES: dict[str, tuple[str, str]] = {
    "BAAI/bge-small-en-v1.5": (_BGE_QUERY, ""),
    "BAAI/bge-base-en-v1.5": (_BGE_QUERY, ""),
    "BAAI/bge-large-en-v1.5": (_BGE_QUERY, ""),
    "nomic-ai/nomic-embed-text-v1": ("search_query: ", "search_document: "),
    "nomic-ai/nomic-embed-text-v1.5": ("search_query: ", "search_document: "),
    "intfloat/multilingual-e5-small": ("query: ", "passage: "),
    "intfloat/multilingual-e5-base": ("query: ", "passage: "),
    "intfloat/multilingual-e5-large": ("query: ", "passage: "),
}


class UnknownEmbedder(ValueError):
    def __init__(self, kind: str, message: str | None = None):
        super().__init__(message or f"unknown embedder {kind!r}; available: {', '.join(EMBEDDERS)}")
        self.kind = kind


def resolve_embedder(kind: str | None = None) -> str:
    """The embedder to use: the explicit kind, else PV_MEMORY_EMBEDDER, else the default."""
    return kind or os.environ.get("PV_MEMORY_EMBEDDER") or DEFAULT_EMBEDDER


def model_cache() -> str | None:
    """Where downloaded model weights are kept: PV_MEMORY_EMBED_CACHE, else models/ in PV_MEMORY_DATA_DIR, else the
    runtime's own default (often a temporary directory, so weights download again after a restart)."""
    if path := os.environ.get("PV_MEMORY_EMBED_CACHE"):
        return path
    if data := os.environ.get("PV_MEMORY_DATA_DIR"):
        return str(Path(data) / "models")
    return None


def unit(vector: Sequence[float]) -> list[float]:
    """The vector scaled to length 1, as the index's cosine arithmetic assumes."""
    norm = sum(x * x for x in vector) ** 0.5 or 1.0
    return [float(x) / norm for x in vector]


def open_embedder(kind: str | None = None, model: str | None = None) -> Embedder | None:
    """The configured embedder, or None for `none`. The model comes from `model`, else PV_MEMORY_EMBED_MODEL, else
    the runtime's default."""
    kind = resolve_embedder(kind)
    if kind == "none":
        return None
    model = model or os.environ.get("PV_MEMORY_EMBED_MODEL")
    if kind == "fastembed":
        from pv_memory.storage.embedders.fastembed import DEFAULT_MODEL, FastembedEmbedder

        return FastembedEmbedder(model or DEFAULT_MODEL)
    raise UnknownEmbedder(kind)
