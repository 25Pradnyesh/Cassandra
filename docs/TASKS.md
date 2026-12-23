# Who does what

Updated 2026-12-23, evening. Target: version 1 on 31 December.

- **Claude** leads: it does the important tasks, writes the briefs, reviews every diff, runs every test and makes the commits.
- **Codex** (`gpt-6.2-sol`, medium effort, never an Astra model) does well-defined engine tasks, each in its own clone.
- **Gemini** (`gemini-4-hydrogen-medium`, read-only) designs screens and words. Claude builds and tests them.
- **Owner** decides what is marked "Owner" below.

## Now and next

| # | Task | PRD | Who | State |
|---|---|---|---|---|
| 14 | Pick from the [design proposal](proposals/report-and-check-page.md): report page and "Check another audit" page | W2, W7 | Owner | Three decisions at the end of the proposal, on their laptop |
| 7 | Build the approved front end, with the new scores | W1-W7 | Claude, from Gemini's proposal | After 14 |
| 17 | API route for the claim checker, with line numbers for highlighting | W7 | Codex | After 14 |
| 11 | Two-minute demo video | Plan | Gemini writes the script, Claude records | After 7 |
| 12 | Make the repository public | Plan | Owner decides, Claude does it | MIT licence is in place |
| 16 | Kaggle account and phone check, then start the training with [finetune/](../finetune/README.md) | Stretch | Owner | On their laptop. Scripts are ready but untested on a GPU |

## Done

| # | Task | PRD | Who | Result |
|---|---|---|---|---|
| 1 | Cut false alarms on clean contracts | V8a | Claude | 1 of 12 unseen clean contracts flagged, 5 counting notes |
| 2 | Keep the bugs Slither already reported | V8a | Claude | None of Slither's 11 lost on the unseen set |
| 3 | Unseen test for 1 and 2 | V8a | Claude | `holdout`: 12 buggy and 12 clean cases, picked by hash. Used up on 23 Dec |
| 4 | Say why a finding was not proven | E8b | Codex | Merged |
| 5 | Put contract-level code on the coverage list | E2a | Codex | Merged |
| 6 | Judge order test | V6 | Codex wrote, Claude ran | 3 of 69 verdicts changed when reversed, 1 of 69 when asked twice |
| 8 | Fine-tuning data and training script | Stretch | Codex, fixed by Claude | 152 training and 52 test functions. Little data: six bug classes have under 10 examples |
| 9 | Fresh-clone test | Goal 5 | Claude | Every README step works. One test needed an extra compiler; it now skips and says so |
| 15 | Claim checker on a real tool's report | E10 | Claude | Pashov's auditor, one contract. Three functions proven, two findings without code; three faults found in our checker and fixed |
| 13 | Claim checker | E10, V11 | Claude | 61 of 61 seen functions proven with one extra sentence in the prompt, 0 of 61 without |
| 7a | Home page: painted ceiling | W1 | Gemini painted, Claude built | Approved direction, live in `web/` |

**Postponed by the owner until after version 1:** 10, the exploit writer (E8, V10).

## Rules
- **No front-end change starts before the owner says so**, in chat or in the
  [front-end sheet](https://claude.ai/artifact/Au36gW5AxPpN5ZZpwFG6VD).
- Two agents never edit the same files at once. Each Codex job gets its own clone.
- Agents do not commit. Claude makes one commit per finished piece and pushes it to the private repository.
- No commits while `cassandra_audit.evals` runs: its `--resume` needs the same commit.
- Watch the quota: a full audit is about 90,000 input tokens.
