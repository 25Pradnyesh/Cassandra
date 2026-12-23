"""Compare the four retrieval modes on the checked-in relevance labels."""

import json
from statistics import mean, median
from time import perf_counter

from .corpus import ROOT
from .retrieval import POOL_SIZE, Index, fuse

DATA = ROOT / "data" / "rag"
METHODS = ("dense", "bm25", "hybrid", "hybrid_rerank")


def measure(ids: list[str], relevant: set[str]) -> dict[str, float]:
    scores = {f"recall@{k}": len(relevant.intersection(ids[:k])) / len(relevant) for k in (1, 3, 5)}
    scores["mrr@10"] = next((1 / rank for rank, key in enumerate(ids[:10], 1) if key in relevant), 0.0)
    return scores


def main() -> None:
    queries = [json.loads(line) for line in (DATA / "queries.jsonl").read_text(encoding="utf-8").splitlines()]
    index = Index()
    missing = {key for row in queries for key in row["relevant_ids"]} - index.chunks.keys()
    if missing:
        raise ValueError(f"Unknown relevance labels: {sorted(missing)}")

    warmup = "Review a contract's input validation and state transitions."
    candidates = fuse(index.dense(warmup, POOL_SIZE), index.lexical(warmup, POOL_SIZE), POOL_SIZE)
    index.rerank(warmup, candidates)

    rows = []
    for row in queries:
        query = row["query"]
        relevant = set(row["relevant_ids"])
        start = perf_counter()
        dense = index.dense(query, POOL_SIZE)
        after_dense = perf_counter()
        lexical = index.lexical(query, POOL_SIZE)
        after_bm25 = perf_counter()
        hybrid = fuse(dense, lexical, POOL_SIZE)
        after_fusion = perf_counter()
        reranked = index.rerank(query, hybrid)
        after_rerank = perf_counter()
        rankings = (dense, lexical, hybrid, reranked)
        seconds = (after_dense - start, after_bm25 - after_dense, after_fusion - start, after_rerank - start)
        results = {}
        for method, ranking, elapsed in zip(METHODS, rankings, seconds):
            ids = [hit.id for hit in ranking[:10]]
            results[method] = {**measure(ids, relevant), "latency_ms": elapsed * 1000, "top_ids": ids}
        rows.append({**row, "results": results})

    summary = {}
    for method in METHODS:
        method_rows = [row["results"][method] for row in rows]
        summary[method] = {metric: mean(item[metric] for item in method_rows)
                           for metric in ("recall@1", "recall@3", "recall@5", "mrr@10", "latency_ms")}
        summary[method]["median_latency_ms"] = median(item["latency_ms"] for item in method_rows)
    result = {"query_count": len(rows), "chunk_count": len(index.chunks),
              "summary": summary, "queries": rows}
    (DATA / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("query_count", "chunk_count", "summary")}, indent=2))


if __name__ == "__main__":
    main()
