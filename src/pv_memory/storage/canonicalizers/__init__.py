# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Canonicalizers: optional models behind core's canonicalizer hook (ADR-019), one module per runtime.

ADR-019 (accepted 2026-12-08): the cross-encoder is the default whenever its runtime, the fastembed extra, is
installed; otherwise the default is `none`, core's normalized exact matching with no model. PV_MEMORY_CANONICALIZER
picks any of them explicitly, and PV_MEMORY_CANONICALIZER_THRESHOLD sets the match threshold (the cross-encoder's
default is 0.9, the most cautious setting measured). A canonicalizer can only choose among the candidates it is
given or answer "new", and core validates its answer. Core reaches them only through `open_canonicalizer` and the
types below, never by importing a runtime module.

Every canonicalizer here runs on the server host. One that sends text elsewhere, or needs a new package, needs the
user's approval before it is added (CLAUDE.md).
"""
from __future__ import annotations

import importlib.util
import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

CANONICALIZERS = ("none", "embedding", "cross_encoder", "fuzzy")
NO_MODEL = "none"
log = logging.getLogger("pv_memory.canonicalizers")


@dataclass(frozen=True)
class Candidates:
    """What a claim may be mapped onto: the store's entity ids and its predicates with their cardinality."""

    entities: frozenset[str]
    predicates: Mapping[str, str]


@dataclass(frozen=True)
class Choice:
    """A canonicalizer's answer: an existing entity and predicate, or None for "new"."""

    entity: str | None
    predicate: str | None


class Canonicalizer(Protocol):
    name: str

    def choose(self, subject: str, predicate: str, statement: str, candidates: Candidates) -> Choice: ...


class UnknownCanonicalizer(ValueError):
    def __init__(self, kind: str, message: str | None = None):
        super().__init__(message or f"unknown canonicalizer {kind!r}; available: {', '.join(CANONICALIZERS)}")
        self.kind = kind


def default_canonicalizer() -> str:
    """The cross-encoder when the fastembed extra is installed, else no model (ADR-019)."""
    return "cross_encoder" if importlib.util.find_spec("fastembed") is not None else NO_MODEL


def resolve_canonicalizer(kind: str | None = None) -> str:
    """The canonicalizer to use: the explicit kind, else PV_MEMORY_CANONICALIZER, else the default."""
    return kind or os.environ.get("PV_MEMORY_CANONICALIZER") or default_canonicalizer()


def threshold_setting() -> float | None:
    value = os.environ.get("PV_MEMORY_CANONICALIZER_THRESHOLD")
    return float(value) if value else None


def open_canonicalizer(kind: str | None = None, model: str | None = None,
                       threshold: float | None = None) -> Canonicalizer | None:
    """The configured canonicalizer, or None for `none` (core's exact matcher). The model comes from `model`, else
    PV_MEMORY_CANONICALIZER_MODEL, else the runtime's default; the threshold from `threshold`, else
    PV_MEMORY_CANONICALIZER_THRESHOLD, else the runtime's default. When nothing was chosen explicitly and the default
    cannot start (its model cannot be downloaded, say), the server falls back to exact matching and logs why; an
    explicit choice that cannot start raises."""
    explicit = bool(kind or os.environ.get("PV_MEMORY_CANONICALIZER"))
    kind = resolve_canonicalizer(kind)
    if kind == NO_MODEL:
        return None
    try:
        return _open(kind, model or os.environ.get("PV_MEMORY_CANONICALIZER_MODEL"),
                     threshold if threshold is not None else threshold_setting())
    except Exception as e:
        if explicit:
            raise
        log.warning("the default canonicalizer (%s) could not start, so exact matching is used: %s", kind, e)
        return None


def _open(kind: str, model: str | None, threshold: float | None) -> Canonicalizer:
    if kind == "embedding":
        from pv_memory.storage.canonicalizers.embedding import EmbeddingCanonicalizer
        from pv_memory.storage.embedders import open_embedder

        embedder = open_embedder("fastembed", model)
        assert embedder is not None
        return EmbeddingCanonicalizer(embedder) if threshold is None else EmbeddingCanonicalizer(embedder, threshold)
    if kind == "cross_encoder":
        from pv_memory.storage.canonicalizers.cross_encoder import DEFAULT_MODEL, CrossEncoderCanonicalizer

        if threshold is None:
            return CrossEncoderCanonicalizer(model or DEFAULT_MODEL)
        return CrossEncoderCanonicalizer(model or DEFAULT_MODEL, threshold)
    if kind == "fuzzy":
        from pv_memory.storage.canonicalizers.fuzzy import FuzzyCanonicalizer

        return FuzzyCanonicalizer() if threshold is None else FuzzyCanonicalizer(threshold)
    raise UnknownCanonicalizer(kind)
