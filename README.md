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

**Current version, contracts it had never been run on (`holdout`)**

| Tool | Bugs found, right class | Clean contracts flagged | Clean flagged, counting minor remarks |
|---|---|---|---|
| Slither | 11 of 12 (95% CI 0.65–0.99) | 4 of 12 (0.14–0.61) | 4 of 12 |
| **Cassandra** | 12 of 12 (0.76–1.00) | 1 of 12 (0.02–0.35) | 5 of 12 |

One run per contract, 24 contracts picked by hash before any run. **This does not show that Cassandra beats Slither:**
- The two tools differ by one bug, and all the intervals overlap.
- Cassandra now files minor remarks as notes, which are not counted as flags. Slither has no such pile: all 4 of its
  flags are low severity. Hide its low-severity alerts and it scores 11 of 12 bugs and 0 of 12 clean flagged.
- Cassandra reads Slither's alerts. One of its 12 bugs came only from a Slither alert it passed on.
- 8 of the 12 bugs are unchecked calls, which Slither is good at. The buggy contracts are public, so the model may
  remember them. The clean ones were written for this project.

**Older version, before the judge learned to separate bugs from notes**

| Set | Tool | Bugs found, right class | Clean contracts flagged |
|---|---|---|---|
| Known contracts (SmartBugs, dev) | Slither | 10 of 17 (95% CI 0.36–0.78) | 2 of 4 |
| | **Cassandra** | **12 of 17** (0.47–0.87) | **1 of 4** |
| | Both together | 16 of 17 (0.73–0.99) | 3 of 4 |
| New contracts (`data/fresh`) | Slither | 3 of 8 (0.14–0.69) | 3 of 8 |
| | **Cassandra** | **8 of 8** (0.68–1.00) | **6 of 8** |

One run per contract, `gpt-6.2-sol` at medium effort, 2026-12-23. What this does and does not show:
- **That version was noisy.** It raised something on 6 of 8 new clean contracts. All 10 of those findings were
  medium or low, none high. Some describe real trade-offs, but they still cost a reader time.
- On the known set the intervals overlap, so this does not show it beats Slither there.
- It reads Slither's alerts as hints and still missed 4 bugs Slither had reported.
- The new contracts were written by an AI model, with one planted bug each. That is easier than real code.
- "Both together" was computed afterwards from the two result files. It is not a mode you can run.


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
- Imported files are listed as not checked, not read. State variables and inheritance are listed as not proven.
- No measured advantage over Slither with its low-severity alerts hidden, on the one unseen set so far.
- No finding is confirmed by an exploit yet. The checker that would decide is built (`exploit.py`), but in a
  first trial of 8 attempts none was confirmed and the model provider's safety filter refused 4.
- If one line of a function survives, the quote check can still be fooled.

Plan and requirements: [docs/PRD.md](docs/PRD.md). Similar projects: [survey](docs/research/competitors.md).
