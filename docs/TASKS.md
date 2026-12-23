# Who does what

Claude leads: it does the important tasks, writes the briefs, reviews every diff and makes the commits.
Codex (`gpt-6.2-sol`, medium effort, never an Astra model) does the well-defined engine tasks.
Gemini (`gemini-4-hydrogen-medium`, read-only) designs the UI and UX; Claude builds and tests it.

The owner approves front-end changes in the [front-end sheet](https://claude.ai/artifact/Au36gW5AxPpN5ZZpwFG6VD).
**No front-end change starts before its row says "Go ahead".**

| # | Task | PRD | Who | State |
|---|---|---|---|---|
| 1 | Cut false alarms on clean contracts (6 of 8 flagged) without losing recall | V8a | Claude | Done: 1 of 12 unseen clean contracts flagged, 5 counting notes |
| 2 | Keep the bugs Slither already reported (4 lost on `dev`) | V8a | Claude | Done: none of Slither's 11 lost on the unseen set |
| 3 | Unseen test for 1 and 2 | V8a | Claude | Codex declined to write contracts with planted bugs. Used instead: `holdout`, 12 buggy and 12 clean cases of the unused test split, picked by hash before any run. Used up on 23 Dec |
| 4 | Say why a finding was not proven: missing imports, does not compile | E8b | Codex | Done |
| 5 | Put contract-level code on the coverage list | E2a | Codex | Done |
| 6 | Judge order test | V6 | Codex | Ready |
| 7 | Approved front-end changes | W1-W6 | Gemini designs, Claude builds | Home page done. Report page and new score table wait for the owner |
| 8 | Fine-tuning data and scripts (training needs the owner's sign-in) | Stretch | Codex | Ready |
| 9 | Fresh-clone test following the README | Goal 5 | Codex | Ready |
| 10 | Exploit writer | E8, V10 | Claude | Postponed by the owner until after v1 |
| 11 | Demo video | Plan | Claude and Gemini | After 7 |
| 12 | Public release (private repository exists) | Plan | Claude | MIT licence added. Date waits for the owner |

## Rules
- Two agents never edit the same files at once. Tasks 1, 2, 4, 5 all touch `agents/graph.py`: run them one after another.
- Agents do not commit. Claude reviews, runs every test, then makes one commit per finished piece and pushes it
  to the private GitHub repository. Making it public needs the owner's yes.
- No commits during a benchmark run. Watch the quota: a full audit is about 90,000 input tokens.
