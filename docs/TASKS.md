# Who does what

Updated 2026-12-24. Target: version 1 on 31 December.

- **Claude** leads: it does the important tasks, writes the briefs, reviews every diff, runs every test and makes the commits.
- **Codex** (`gpt-6.2-sol`, medium effort, never an Astra model) does well-defined engine tasks, each in its own clone.
- **Gemini** (`gemini-4-hydrogen-medium`, read-only) designs screens and words. Claude builds and tests them.
- **Owner** decides what is marked "Owner" below.

## Now and next

| # | Task | PRD | Who | State |
|---|---|---|---|---|
| 11 | Two-minute demo video | Plan | Claude records | [Script by Gemini](proposals/demo-script.md) needs new scenes: the site looks different now. Voice or captions: the owner decides |
| 12 | Make the repository public | Plan | Owner decides, Claude does it | The licence is MIT |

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
| 27 | Read imported files | PRD | Claude | Foundry and npm layouts, Slither and agents; tried on one real project (Phi): a bug missed before was found, one run, not measured |
| 25 | Test on real audited contracts | Evals | Claude ran it, Gemini audited | 22 of 35 confirmed bugs found, 0 of 32 reported again after the fix |
| 15 | Claim checker on a real tool's report | E10 | Claude | Pashov's auditor, one contract. Three functions proven, two findings without code; three faults found in our checker and fixed |
| 13 | Claim checker | E10, V11 | Claude | 61 of 61 seen functions proven with one extra sentence in the prompt, 0 of 61 without |
| 16 | Fine-tuning run on a Kaggle GPU | Stretch | Owner signed in, Claude ran it | 30 of 52 right after training, 7 before. Always answering "no bug" gets 37, so it is not used. [Result](../finetune/README.md#result) |
| 17 | Server route for the claim checker, with the exact lines a quote matches | W7 | Claude, after Codex hit its limit | `POST /api/claims` |
| 19 | Agent for money logic bugs | E2 | Claude | Built, see 18 |
| 18 | Measure the money logic agent on the sealed set, then check an older set | V12 | Claude | 8 of 10 bugs by the rule, 7 after reading them, 4 of 10 clean twins flagged. `dev` did not get worse; `fresh` and `holdout` not run again |
| 22 | Put the website online for sharing, painting fills the hero | W1 | Claude | https://cassandra-audit.vercel.app, saved reports only |
| 20 | Engine review: 8 faults proven | E4, E10 | Claude helper found, Claude fixed 7 | The last one is in the exploit writer, see 10 |
| 21 | Check before going public | Plan | Claude helper | No secrets in the history |
| 14 | Design references for the website | W1-W7 | Owner | Two Pinterest pins, 23 Dec: a blue engraved hero and an engraved coast footer |
| 7 | Rebuild the front end in that style: home, report, "Check another audit", new scores, money logic class | W1-W7 | Claude built, Gemini engraved and criticised | The painted ceiling (7a) is gone. Rules in [DESIGN.md](DESIGN.md) |
| 23 | Run the two sample audits again with all six agents | W2 | Claude | 203,545 input tokens for both. Every reported bug was read against the contract and holds; one real bug was filed as a note |
| 24 | Review the whole backend | E4, E10 | Claude and Gemini read it, Claude fixed it | Hostile text can no longer hang it, and two ways to lose a finding are closed. See [STATUS.md](STATUS.md) |

**Postponed by the owner until after version 1:** 10, the exploit writer (E8, V10).

## Rules
- Two agents never edit the same files at once. Each Codex job gets its own clone.
- Agents do not commit. Claude makes one commit per finished piece and pushes it to the private repository.
- No commits while `cassandra_audit.evals` runs: its `--resume` needs the same commit.
- Watch the quota: a full audit is about 90,000 input tokens.
