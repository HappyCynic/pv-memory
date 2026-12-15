# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The fastembed embedder: ONNX models on the CPU, with no PyTorch. Installed with the `pv-memory[fastembed]` extra.

Model weights download once from Hugging Face into the model cache; statements and questions never leave the host.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pv_memory.storage.embedders import EXTRAS, PREFIXES, UnknownEmbedder, model_cache, unit

DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"


class FastembedEmbedder:
    def __init__(self, model: str, runtime: Any | None = None):
        if runtime is None:
            try:
                from fastembed import TextEmbedding  # type: ignore[import-not-found,unused-ignore]
            except ImportError as e:
                raise UnknownEmbedder("fastembed", f"the fastembed embedder needs its runtime: install "
                                                   f"{EXTRAS['fastembed']}") from e
            runtime = TextEmbedding(model_name=model, cache_dir=model_cache())
        self.runtime = runtime
        self.model = model
        self.name = f"fastembed:{model}"
        self.query_prefix, self.document_prefix = PREFIXES.get(model, ("", ""))
        self.dim = len(self._embed(["dimension"])[0])

    def _embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [unit(list(vector)) for vector in self.runtime.embed(list(texts))]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed([self.document_prefix + t for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._embed([self.query_prefix + text])[0]
