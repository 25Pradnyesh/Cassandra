# Competitor survey (2026-12-22, extended 2026-12-23)

115 entries: 19 commercial products, 29 open-source tools, papers and benchmarks, 67 ETHGlobal projects.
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
| [Pashov Solidity Auditor](https://github.com/pashov/skills) (MIT) | 12 parallel agents; records a dead agent in the report as lost coverage | checked |
| [Hound](https://github.com/scabench-org/hound) | Shows the share of code and graph nodes the agent visited | checked |
| [Savant](https://savant.chat/) | Bug-class agents, PoC gate on paid tiers | |
| [Watson](https://ethglobal.com/showcase/watson-iwfjt) (ETHOnline 2025) | LangGraph, MCP, Slither, Foundry | checked |
| [Onchor.ai](https://ethglobal.com/showcase/onchor-ai-mkuyn) (2026) | Triage, then deep agent; memory of past findings | checked |

## What Cassandra must not claim
- First, or only, multi-agent auditor; first with PoC-confirmed findings; first to report gaps.
- Best accuracy. Vendors self-report up to 112/117 on EVMbench. Scoring differs, so those numbers
  are not comparable with each other or with ours.

## What the second search changed (23 December)
- **Reporting a failed agent is not special.** Pashov's auditor does it, and calls the alternative "a silent coverage loss".
- **Tracking coverage is not special.** Hound does it. It logs the code it loaded; we check a quote per function and bug
  class. Neither proves the agent reasoned well.
- **Finding more bugs is a weak pitch.** A [study of 83 audit skills](https://arxiv.org/abs/2609.29454) found the model matters
  more than the tool around it. Vendors with bigger budgets already publish benchmark scores.
- **False "all clear" messages do the damage.** In [16,572 audits](https://arxiv.org/abs/2610.32876) of C/C++ code, false
  assurances cut detection by up to 19 points, false alarms did not. That is the closest support we found for our angle.

## Ways to stand out
1. **Check other tools' audits.** Take any agent's report plus the contract, and say which "checked" claims have a quote
   that matches the code. Rivals become inputs. We found no tool doing this.
2. **Publish a "false all-clear" test** others can run: damage the code an agent receives and count what it still calls
   checked. We have a small version (3 contracts); it needs more contracts and a second tool.
3. **Test Slither's silence.** Measure whether our agents trust a missing Slither alert too much, following the study above.

## What still looks open
Not found in any public page we read (which does not prove nobody does it):
1. A per-run matrix of bug class x function that was **not** checked because an agent failed.
2. A published measurement of what agent failure costs: recall with agents broken on purpose, and how
   often the report warned about the bugs that were missed as a result.

Cassandra's evals are built around (2).

## Limits
No logins, so in-app reports may differ from docs. Hacken, Cyfrin and Cantina were searched only
lightly, twice, without finding an AI auditor page. Helix and Magnus are described from third-party or vendor pages only. ETHGlobal coverage depends on its search and may be incomplete.
