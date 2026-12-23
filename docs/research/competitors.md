# Competitor survey (2026-12-22)

103 entries: 17 commercial products, 19 open-source tools, papers and benchmarks, 67 ETHGlobal projects.
Full data with evidence URLs: [competitors.json](competitors.json). Collected by AI agents from public
pages; "unknown" means the pages did not say. Entries marked **checked** below were re-read at the source.

## Closest matches

| Project | What it shares with Cassandra | |
|---|---|---|
| [SwarmProof](https://ethglobal.com/showcase/swarmproof-9yxyf) (ETHOnline 2026) | Parallel bug-class agents, consensus step, sandboxed PoC, MCP | checked |
| [Plamen](https://github.com/PlamenTSV/plamen) (MIT) | Multi-agent, RAG, MCP, verified PoCs; lists unfinished work in Appendix B | checked |
| [Olympix BugPoCer](https://olympix.github.io/cli/bugpocer/) | "Verified" needs a working PoC, otherwise "Needs Further Review" | checked |
| [QuillShield](https://www.quillaudits.com/quillshield/guides/guides/workflows) | Staged planner and parallel agents; fails the audit if every agent in a stage fails | checked |
| [V12](https://docs.v12.sh/docs/repositories) | Marks commits "Partially reviewed" and files "Not reviewed" | checked |
| [Savant](https://savant.chat/) | Bug-class agents, PoC gate on paid tiers | |
| [Watson](https://ethglobal.com/showcase/watson-iwfjt) (ETHOnline 2025) | LangGraph, MCP, Slither, Foundry | checked |
| [Onchor.ai](https://ethglobal.com/showcase/onchor-ai-mkuyn) (2026) | Triage, then deep agent; memory of past findings | checked |

## What Cassandra must not claim
- First, or only, multi-agent auditor; first with PoC-confirmed findings; first to report gaps.
- Best accuracy. Vendors self-report up to 112/117 on EVMbench. Scoring differs, so those numbers
  are not comparable with each other or with ours.

## What still looks open
Not found in any public page we read (which does not prove nobody does it):
1. A per-run matrix of bug class x function that was **not** checked because an agent failed.
2. A published measurement of what agent failure costs: recall with agents broken on purpose, and how
   often the report warned about the bugs that were missed as a result.

Cassandra's evals are built around (2).

## Limits
No logins, so in-app reports may differ from docs. Hacken, Cyfrin and Cantina were searched only
lightly, and Trail of Bits was not searched. ETHGlobal coverage depends on its search and may be incomplete.
