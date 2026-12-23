# Who does what

Updated 2026-12-23, evening. Target: version 1 on 31 December.

- **Claude** leads: it does the important tasks, writes the briefs, reviews every diff, runs every test and makes the commits.
- **Codex** (`gpt-6.2-sol`, medium effort, never an Astra model) does well-defined engine tasks, each in its own clone.
- **Gemini** (`gemini-4-hydrogen-medium`, read-only) designs screens and words. Claude builds and tests them.
- **Owner** decides what is marked "Owner" below.

## Now and next

| # | Task | PRD | Who | State |
|---|---|---|---|---|
| 13 | Claim checker: compare another tool's audit with the contract | E10 | Claude | Built and tested, trial running |
| 6 | Judge order test: do verdicts change when findings are listed in another order? | V6 | Codex writes, Claude runs it | In progress |
| 8 | Fine-tuning data and training script (training is the owner's Kaggle step) | Stretch | Codex | In progress |
| 14 | Design proposal: report page, and a "Check another audit" page | W2, W7 | Gemini | In progress |
| 9 | Fresh-clone test: follow the README in an empty folder | Goal 5 | Claude (Codex has no network installs) | Next, after 6 and 8 are merged |
| 7 | Build the approved front end, with the new scores | W1-W7 | Claude, from Gemini's proposal | Waits for the owner, on their laptop |
| 15 | Claim checker on a real report from another tool | E10 | Claude | After 13. Running another tool costs quota: ask first |
| 11 | Two-minute demo video | Plan | Gemini writes the script, Claude records | After 7 |
| 12 | Make the repository public | Plan | Owner decides, Claude does it | MIT licence is in place |
| 16 | Kaggle account and phone check, then start the training | Stretch | Owner | On their laptop |

## Done

| # | Task | PRD | Who | Result |
|---|---|---|---|---|
| 1 | Cut false alarms on clean contracts | V8a | Claude | 1 of 12 unseen clean contracts flagged, 5 counting notes |
| 2 | Keep the bugs Slither already reported | V8a | Claude | None of Slither's 11 lost on the unseen set |
| 3 | Unseen test for 1 and 2 | V8a | Claude | `holdout`: 12 buggy and 12 clean cases, picked by hash. Used up on 23 Dec |
| 4 | Say why a finding was not proven | E8b | Codex | Merged |
| 5 | Put contract-level code on the coverage list | E2a | Codex | Merged |
| 7a | Home page: painted ceiling | W1 | Gemini painted, Claude built | Approved direction, live in `web/` |

**Postponed by the owner until after version 1:** 10, the exploit writer (E8, V10).

## Rules
- **No front-end change starts before the owner says so**, in chat or in the
  [front-end sheet](https://claude.ai/artifact/Au36gW5AxPpN5ZZpwFG6VD).
- Two agents never edit the same files at once. Each Codex job gets its own clone.
- Agents do not commit. Claude makes one commit per finished piece and pushes it to the private repository.
- No commits while `cassandra_audit.evals` runs: its `--resume` needs the same commit.
- Watch the quota: a full audit is about 90,000 input tokens.
