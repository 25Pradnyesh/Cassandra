import json
from types import SimpleNamespace

import numpy as np
import pypdf
import pytest
from rank_bm25 import BM25Okapi

from cassandra_audit.rag import Hit, retrieval, search
from cassandra_audit.rag.corpus import Chunk, audit_chunks, swc_chunks
from cassandra_audit.rag.eval import DATA, measure


def test_chunk_ids_and_section_boundaries(tmp_path, monkeypatch):
    entry = tmp_path / "SWC-107.md"
    entry.write_text("# Title\n\nCallback ordering\n\n## Description\n\nState is stale.\n"
                     "## Remediation\n\nUpdate state first.\n## Samples\n\nExcluded sample.\n",
                     encoding="utf-8")
    [chunk] = swc_chunks(entry)
    assert chunk.id == "SWC-107"
    assert chunk.title == "Callback ordering"
    assert "Update state first" in chunk.text
    assert "Excluded sample" not in chunk.text

    text = ("4. Check callback ordering\nSeverity: medium\nDescription\n"
            "The recorded state has not been updated when the callback runs, so its view is stale.\n"
            "Exploit Scenario\nExcluded example here.\nRecommendation\n"
            "Apply the required state changes before sending control outside the current contract.")
    page = SimpleNamespace(extract_text=lambda **_: text)
    monkeypatch.setattr(pypdf, "PdfReader", lambda _: SimpleNamespace(pages=[page]))
    chunks = audit_chunks(tmp_path / "report.pdf", "report")
    assert [chunk.id for chunk in chunks] == ["audit:report:f4:description:1", "audit:report:f4:recommendation:1"]
    assert all(chunk.source.endswith("#page=1") for chunk in chunks)
    assert all("Excluded example" not in chunk.text for chunk in chunks)


def test_search_lazily_persists_and_reopens_index(tmp_path, monkeypatch):
    cache = tmp_path / "rag"
    chunks = [Chunk(id=key, title=title, text=title, source="https://example.com")
              for key, title in [("a", "callback"), ("b", "compiler"), ("c", "timelock")]]

    def encode(values, **_):
        def vector(value):
            return [1, 0, 0] if "callback" in value else [0, 1, 0] if "compiler" in value else [0, 0, 1]

        return np.array(vector(values) if isinstance(values, str) else [vector(value) for value in values])

    monkeypatch.setattr(retrieval, "embedder", lambda _: SimpleNamespace(encode=encode))
    monkeypatch.setattr(retrieval, "load_corpus", lambda _: chunks)
    monkeypatch.setattr(retrieval, "cross_encoder", lambda _: SimpleNamespace(predict=lambda pairs, **_: range(len(pairs))))
    monkeypatch.setattr(retrieval, "_index", None)
    index_type = retrieval.Index
    monkeypatch.setattr(retrieval, "Index", lambda: index_type(cache))

    assert search("  ") == []
    assert search("callback", k=0) == []
    assert not cache.exists()
    [hit] = search("callback", k=1, rerank=False)
    assert isinstance(hit, Hit) and hit.id == "a"
    assert retrieval._index.reranker is None
    assert search("callback", k=1)[0].id != hit.id

    def fail(_):
        raise AssertionError("persisted index should avoid reading source documents")

    monkeypatch.setattr(retrieval, "load_corpus", fail)
    monkeypatch.setattr(retrieval, "_index", None)
    assert search("callback", k=1, rerank=False)[0] == hit

    with retrieval._index.disk_lock, retrieval._index._client() as db:
        db.delete_collection("chunks")
    monkeypatch.setattr(retrieval, "load_corpus", lambda _: chunks)
    monkeypatch.setattr(retrieval, "_index", None)
    assert search("callback", k=1, rerank=False)[0] == hit


def test_lexical_ranking_requires_a_shared_word():
    index = retrieval.Index.__new__(retrieval.Index)
    index.chunks = {key: Chunk(id=key, title=key, text=key, source="test") for key in ("alpha", "beta")}
    index.bm25 = BM25Okapi([retrieval.tokens(index.passage(chunk)) for chunk in index.chunks.values()])

    assert index.lexical("missing", 2) == []
    match, = index.lexical("alpha", 2)
    assert match.id == "alpha" and match.score == 0


def test_reciprocal_rank_fusion_and_metrics():
    def hit(key):
        return Hit(id=key, title=key, text=key, source="https://example.com", score=0.0)

    fused = retrieval.fuse([hit("a"), hit("b")], [hit("c"), hit("b")], 3)
    assert [item.id for item in fused] == ["b", "a", "c"]
    assert fused[0].score == 2 / 62
    assert measure(["wrong", "a", "wrong-again", "b"], {"a", "b"}) == {
        "recall@1": 0.0, "recall@3": 0.5, "recall@5": 1.0, "mrr@10": 0.5,
    }


@pytest.mark.parametrize("changed", ["corpus", "EMBEDDER", "EMBEDDER_REV"])
def test_index_rebuilds_when_its_inputs_change(tmp_path, monkeypatch, changed):
    from cassandra_audit.rag import corpus

    source = tmp_path / "corpus.py"
    source.write_bytes(b"first corpus")
    monkeypatch.setattr(corpus, "__file__", str(source))
    monkeypatch.setattr(retrieval, "embedder", lambda _: SimpleNamespace(
        encode=lambda values, **_: np.array([[1.0, 0.0]] * len(values))))

    def load(_):
        return [Chunk(id="a", title="Corpus", text=source.read_text(), source="test")]

    monkeypatch.setattr(retrieval, "load_corpus", load)
    cache = tmp_path / "cache"
    before = retrieval.Index(cache)
    assert retrieval.Index(cache).path == before.path
    if changed == "corpus":
        source.write_bytes(b"updated corpus")
    else:
        monkeypatch.setattr(retrieval, changed, "updated")
    after = retrieval.Index(cache)
    assert after.path != before.path
    assert after.chunks["a"] == load(cache)[0]


def test_labels_are_unique_and_cover_both_sources():
    rows = [json.loads(line) for line in (DATA / "queries.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len({row["query"] for row in rows}) == len(rows) >= 40
    assert all(row["relevant_ids"] for row in rows)
    keys = {key for row in rows for key in row["relevant_ids"]}
    assert {f"SWC-{number}" for number in range(100, 137)} <= keys
    assert any(key.startswith("audit:") for key in keys)
