# Cassandra

**AI audits you can check.** Cassandra is an open-source AI auditor for Solidity smart contracts.
Five specialist agents look for bugs in parallel, a judge tries to refute them, and the report states
what was found, what was checked, and what was **not** checked.

An agent cannot just say "I checked this function". It must quote a real line from inside it, and
ordinary code compares that quote with the file.

> In the myth, Cassandra told the truth and nobody believed her. This one shows its evidence.

It helps a human reviewer. It does not replace an audit, and "checked" never means "safe".
Not related to the Apache Cassandra database.

## Example

`examples/Treasury.sol` is vulnerable on purpose. These are two real runs, saved in `web/public/samples/`:

| | All agents working | Access-control agent broken on purpose |
|---|---|---|
| Finds `withdraw` reentrancy | yes | yes |
| Finds that anyone can call `setFee` | yes | **no** |
| Report says | access control checked | **access control NOT CHECKED: agent failed after retries** |

## How it works

```mermaid
flowchart LR
  A[Contract] --> B[Slither over MCP] --> C[Planner] --> D[5 agents in parallel]
  D --> E[Quote check in plain code] --> F[Judge] --> G[Similar past bugs] --> H[Report]
```

| Folder | What it does |
|---|---|
| `src/cassandra_audit/agents` | LangGraph pipeline, retries, failure routes, quote check |
| `src/cassandra_audit/mcp_server` | Sandboxed MCP tools: Slither, Foundry, git, files ([details](src/cassandra_audit/mcp_server/README.md)) |
| `src/cassandra_audit/rag` | Hybrid search over past audit findings ([details](src/cassandra_audit/rag/README.md)) |
| `src/cassandra_audit/evals` | Benchmark, baseline and scoring ([details](src/cassandra_audit/evals/README.md)) |
| `src/cassandra_audit/server.py`, `web/` | Local API and web page |

## Measured results

| Test | Result |
|---|---|
| Damaged code still reported as "checked" | 27 of 44 functions when trusting agents, **6 of 44** with quotes (3 contracts, 1 run) |
| Slither baseline, 125 buggy + 12 clean contracts | finds 0.736 of labelled bugs (95% CI 0.65–0.81), flags 4 of 12 clean ones |
| Search over past bugs, 47 queries | recall@5 0.681, MRR 0.592, 57 ms |
| **Cassandra's own bug-finding accuracy** | **not measured yet** |

Raw outputs are in `results/` and `data/rag/`. Limits are explained next to each table in the linked READMEs.

## Run it

Needs [uv](https://docs.astral.sh/uv/), and the [Codex CLI](https://github.com/openai/codex) signed in
(audits use that plan's quota, about 90,000 input tokens for a small contract). Contract source is sent to
that model provider. Tested on Windows 11 only.

```
uv sync --all-extras
uv run solc-select install 0.8.28
uv run python scripts/fetch_rag.py
uv run python -m cassandra_audit.agents examples/Treasury.sol
uv run python -m cassandra_audit.agents examples/Treasury.sol --break access_control=9
```

Web page with the saved reports, plus live audits:

```
cd web && npm install && npm run build && cd ..
uv run python -m cassandra_audit.server      # http://127.0.0.1:8765
```

Tests: `uv run pytest`. They make no model calls. Put Foundry's `forge` on PATH to include the exploit test.

## Not there yet
- Imported files are listed as not checked, not read.
- Exploits can be run in the sandbox, but Cassandra does not write them yet.
- If one line of a function survives, the quote check can still be fooled.

Plan and requirements: [docs/PRD.md](docs/PRD.md). Similar projects: [survey](docs/research/competitors.md).
