# Cassandra RAG

From the Cassandra checkout, fetch the public corpus and run the evaluation.

```powershell
uv run --no-sync python scripts/fetch_rag.py
uv run --no-sync python -m cassandra_audit.rag.eval
uv run --no-sync pytest tests/test_rag.py --basetemp .swarm/b_rag/tmp -p no:cacheprovider
```

The first search builds a local Qdrant index under `data/cache/rag/index-v1`. The first model load downloads pinned safetensors weights to `data/cache/rag/models`. Later searches reuse the index and model files. The search interface runs on CPU and needs no Docker, LLM, or credentials.

```python
from cassandra_audit.rag import search

hits = search("A payout callback can still see the caller's old credit", k=5)
references = [hit.id for hit in hits]
```

`Hit` has `id`, `title`, `text`, `source`, and `score` fields. Store `id` in `Finding.references`. SWC IDs are the registry identifiers. Audit IDs use the pinned report slug, numbered finding or summary, section and part. Audit source links include the PDF page. Scores are specific to the selected ranking mode. Use `rerank=False` to return reciprocal rank fusion scores and skip loading the cross-encoder.

## Sources

| Corpus | Pinned Git revision | License |
| --- | --- | --- |
| [Smart Contract Weakness Classification Registry](https://github.com/SmartContractSecurity/SWC-registry) | `1b6227074ecd180b374e4844153afdda0332f979` | [MIT](https://raw.githubusercontent.com/SmartContractSecurity/SWC-registry/1b6227074ecd180b374e4844153afdda0332f979/LICENSE), copyright Smart Contract Weakness Classification Registry |
| [Trail of Bits publications](https://github.com/trailofbits/publications) | `cede53eb08f8d71f05db125d952b2633d8187d0e` | [CC BY-SA 4.0 repository license](https://raw.githubusercontent.com/trailofbits/publications/cede53eb08f8d71f05db125d952b2633d8187d0e/LICENSE), reports by Trail of Bits |

The pinned PDF filenames are in `REPORTS` in `corpus.py`. The fetch script downloads the Markdown entries and PDFs to ignored `data/cache/rag/corpus`. An inspected Uniswap v4 PDF was omitted from the selection because it includes client-specific licensing language. Downloaded documents are handled as untrusted text during indexing.

The dense model is [BAAI/bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) at `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`. The cross-encoder is [ms-marco-MiniLM-L6-v2](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) at `233902d25c440f23af6f7d6e94d2946bac0bee0a`.

## Retrieval and evaluation

SWC chunks pair each entry's description with its remediation. The PDF parser finds description and recommendation headings inside pages and splits long sections. Qdrant ranks normalized BGE embeddings by cosine similarity. BM25 ranks tokenized titles and chunk text. Reciprocal rank fusion combines both rankings, and MiniLM optionally reranks the fused candidate pool.

The queries in `data/rag/queries.jsonl` were written and labelled by an AI agent with knowledge of the corpus. The labels identify specific passages and represent one acceptable answer per query. They favor SWC categories and selected reports. Some queries name relevant projects or APIs, and relevant alternatives may be unlabelled. This is an in-corpus retrieval benchmark without independent auditor queries or labels.

`data/rag/results.json` records macro recall@1/3/5, MRR@10, mean and median latency, and each query's latency and top-ranked IDs for all four modes. Timing uses warm CPU models and excludes corpus download, index construction, and model initialization. Hybrid latency includes both first-stage searches and fusion. Hybrid plus rerank adds cross-encoder inference.

`uv.exe run --no-sync python -X utf8 -m cassandra_audit.rag.eval` measured 47 queries against 287 chunks. The command used `OMP_NUM_THREADS=4` and the locally cached models.

| Mode | Recall@1 | Recall@3 | Recall@5 | MRR@10 | Mean ms/query |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dense | 0.404 | 0.574 | 0.681 | 0.521 | 55.2 |
| BM25 | 0.426 | 0.574 | 0.681 | 0.523 | 1.8 |
| Hybrid | 0.511 | 0.638 | 0.681 | 0.592 | 57.1 |
| Hybrid + rerank | 0.489 | 0.660 | 0.702 | 0.588 | 1,316.3 |

Reranking reduced recall@1 and MRR@10, improved recall@3 and recall@5, and raised mean latency from 57.1 ms to 1,316.3 ms.

## Known limits

- shortcut: PDF parsing is page-local and depends on recognizable text headings, add document-level layout parsing or OCR when the corpus adds scanned reports or more varied templates.
- shortcut: BM25 rebuilds from saved chunks on process startup and local Qdrant opens for each dense search, profile persistent serving if the corpus or query rate grows.
- shortcut: labels cover a small benchmark authored with access to the corpus, collect independent findings and multiple relevance judgments before using the scores to pick a production ranking configuration.
- shortcut: SWC is a historical registry with legacy Solidity guidance, add maintained sources when the auditor needs current standards coverage.
