# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Embedders: chosen by name, each applying its model's prefixes, and never mixing vectors from two models."""
import sys

import pytest

from pv_memory.storage.embedders import UnknownEmbedder, open_embedder
from pv_memory.storage.embedders.fastembed import FastembedEmbedder
from pv_memory.storage.index import FakeEmbedder, Index, IndexItem

STORE = "mem-core"


def _item(record_id: str, text: str) -> IndexItem:
    return IndexItem(record_id, "semantic", "rev1", None, None, text, {"id": record_id}, ())


class Runtime:
    """Stands in for fastembed's TextEmbedding and remembers what it was asked to embed."""

    def __init__(self):
        self.seen: list[str] = []

    def embed(self, texts):
        self.seen += texts
        return [[1.0, 0.0, 0.0] for _ in texts]


def test_index__embedder_selection__unknown_embedder_refused(monkeypatch):
    monkeypatch.setenv("PV_MEMORY_EMBEDDER", "word2vec")
    with pytest.raises(UnknownEmbedder) as refused:
        open_embedder()
    assert "'word2vec'" in str(refused.value) and "none, fastembed" in str(refused.value)


def test_index__embedder_selection__runtime_not_installed(monkeypatch):
    monkeypatch.setitem(sys.modules, "fastembed", None)  # import fails as if the extra were missing
    with pytest.raises(UnknownEmbedder) as refused:
        open_embedder("fastembed")
    assert "pv-memory[fastembed]" in str(refused.value)


def test_index__embedder_selection__no_embedder_means_full_text_only(monkeypatch, tmp_path):
    monkeypatch.delenv("PV_MEMORY_EMBEDDER", raising=False)
    assert open_embedder() is None and open_embedder("none") is None
    path = tmp_path / "index.sqlite"
    before = Index(path, FakeEmbedder())
    before.put(STORE, _item("clm-1", "Jane works at Acme Corp"), "user")
    before.close()
    index = Index(path, open_embedder())
    tables = {name for (name,) in index.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "vectors" not in tables
    assert index.nearest_scored(STORE, "Jane works at Acme Corp") == []
    assert index.match(STORE, '"acme"') == ["clm-1"]


def test_index__embedder_selection__query_and_document_prefixes_applied():
    runtime = Runtime()
    index = Index(embedder=FastembedEmbedder("nomic-ai/nomic-embed-text-v1.5", runtime=runtime))
    index.put(STORE, _item("clm-1", "Jane works at Acme Corp"), "user")
    index.nearest_scored(STORE, "Who is Jane's employer?")
    assert runtime.seen[-2:] == ["search_document: Jane works at Acme Corp", "search_query: Who is Jane's employer?"]

    bge = FastembedEmbedder("BAAI/bge-small-en-v1.5", runtime=runtime)
    assert (bge.embed_query("q"), bge.embed_documents(["d"])) and runtime.seen[-2:] == [
        "Represent this sentence for searching relevant passages: q", "d"]
    assert bge.name == "fastembed:BAAI/bge-small-en-v1.5" and bge.dim == 3


@pytest.mark.parametrize("dim", [8, 16])
def test_index__embedder_consistency__model_change_re_embeds(tmp_path, dim):
    path = tmp_path / "index.sqlite"
    texts = {"clm-1": "Jane works at Acme Corp", "clm-2": "Jane lives in Springfield"}
    old = Index(path, FakeEmbedder(8, salt="a"))
    for record_id, text in texts.items():
        old.put(STORE, _item(record_id, text), "user")
    old.close()

    index = Index(path, FakeEmbedder(dim, salt="b"))
    assert index.db.execute("SELECT count(*) FROM vectors").fetchone()[0] == len(texts)
    for record_id, text in texts.items():
        (best, similarity), *_ = index.nearest_scored(STORE, text)
        assert best == record_id and similarity == pytest.approx(1.0, abs=1e-5)
    assert index.db.execute("SELECT value FROM meta WHERE key = 'embedder'").fetchone()[0] == f"fakeb dim={dim}"
