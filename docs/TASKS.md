# Who does what

Updated 2027-01-02. Version 1.0.0 was released on 29 December, version 1.1.0 on 31 December.

- **Claude** leads: it writes the briefs, reviews every diff, runs every test and makes the commits.
- **Codex** (`gpt-6.2-sol`, medium effort, never an Astra model) writes code, each task in its own clone.
- **Gemini** (`gemini-4-hydrogen-medium`, read-only) reviews that code, drafts screens and words, and is the model for trial audits. Claude builds and tests.
- **Owner** decides what is in the "Owner" list below.

## Still open

The code is public and version 1.1.0 is released. A stranger on Windows can install it from the README, audit their own contract
with their own AI login, and see what was not checked. On Linux one real audit is still missing.

### Owner

| # | To do | What it unblocks |
|---|---|---|
| 51 | Next: make an API key at a provider, set it on your own computer and run one audit. It costs money (about 37,000 input tokens on average in the newest test) | The README can name one API that was really tried. Today the action is only proven with a stand-in |
| 46 | Open the site on a real phone, go from the home page to a report, and say what looks wrong or blurred | Closes the phone half of 46 |
| 32 | Start the Linux USB stick and follow [Run it](../README.md#run-it) to one audit. Optional: find someone with a Mac to try one audit | Closes 32. Until then the README says that only Windows was tried |
| 47 | Pass on GitHub's answer about the old commits in the other repositories. Cassandra no longer needs it | Closes 47 |

### Waiting for something

| # | Task | Waits for | Done when |
|---|---|---|---|
| 46 | Listen to the site and the local page with a real screen reader. The code side is done, see below | Owner, to listen | Both pages can be used from start to report |
| 48 | Measure again: the agents' prompt changed with 43 and 60, and all test sets are used up. Try two ideas from the missed bugs in the same run: look for the same flaw in sibling functions, and ask what a function fails to check | 36 unseen contracts: done on 2 January, 27 of 36 bugs, Slither 30 of 36 (26 without its low-severity alerts). The 24 of `holdout`, repeated the same day: 12 of 12 bugs again, 1 of 12 clean contracts flagged again. The two ideas need new audited contracts, and so does a less strict judge: in all 9 misses it had an alert of the right class and turned it down | Scores before and after, on contracts nobody tuned for |
| 32 | Full audit on Linux. Only the tests run there today, on GitHub | Owner, at the laptop | One real audit from a fresh clone. A system that was not tried is named in the README |
| 47 | Check that the old commits in the other repositories are gone | GitHub support | None of them opens by its ID |

The demo video (11) is on hold and does not block the release. Its [script](proposals/demo-script.md) needs new scenes.

## Left to reach its full potential, after version 1

| # | Task | Why it matters |
|---|---|---|
| 45 | Hosted version, where a visitor audits without installing | The only way for people who do not use a terminal. It needs accounts, limits, isolation, privacy terms and money for models and servers, so the owner decides first |
| 10 | Confirm findings with a working exploit (E8, V10) | Postponed by the owner until after version 1. Blocked: the model provider's safety filter refuses it without approved access |

After version 1 the owner also decides on 45: is a hosted version wanted, and with what budget?

## Done

| # | Task | PRD | Who | Result |
|---|---|---|---|---|
| 57 | Look for bugs that need two contracts together | Plan | Codex wrote it, Gemini and Claude reviewed it | One more call at the end of a folder audit. On 17 real projects it found 7 of 18 confirmed bugs, 2 of them missed by the audits file by file, and none on the fixed versions. Not released yet |
| 58 | Let the GitHub Action audit a folder | Plan | Codex wrote it, Claude reviewed it | Only changed contracts on a pull request, at most five by default. Tested without a real API. Not released yet |
| 61 | Use fewer tokens | Plan | Claude | Codex calls no longer carry its own instructions and tools: 90,000 to about 35,000 input tokens for a small contract. Not released yet |
| 62 | Gemini answers that were lost or cut | Plan | Claude | `agy` often returned empty lists, and cut prompts over about 190,000 characters without saying so. Now it is asked for JSON, and a prompt that is too long is refused. Not released yet |
| 59 | Release version 1.1.0 | Plan | Owner decided, Claude tried and published it | [v1.1.0](https://github.com/25Pradnyesh/Cassandra/releases/tag/v1.1.0) has 39, 43 and 46. Before the release the action ran on GitHub from the same code, with a stand-in for the API: all three trial cases passed |
| 60 | Ask for a quote of every state write and external call | E4 | Codex built it and ran the tests, Claude reviewed | Damaged code reported as checked: 6 of 44 to 0 of 44, and 5 of 25 to 1 of 25 on contracts not used for the design. Not released yet; bug-finding scores not measured again (48). Details in the [evals README](../src/cassandra_audit/evals/README.md) |
| 39 | Audit a whole project in one run | PRD | Codex wrote it, Claude shortened it, Gemini reviewed it | `cassandra audit <folder>` lists the contracts and the rough cost, `--yes` starts. One SARIF file for all. Tried for real on a folder with two small contracts |
| 43 | Check state variables and inheritance | PRD | Codex wrote it, Gemini and Claude reviewed it | Agents must quote these lines too. Trial with old and new code on seven small contracts, one run each: all three planted bugs explained by an agent (before: one, the other two were bare Slither alerts), no false alarm on the three fixed twins, nothing lost on Treasury. We wrote these contracts ourselves, so this is no score, see 48 |
| 46 | Screen reader, the code side | W1 | Gemini reviewed, Claude fixed and tested in a browser | "Show line" moves to that line, quoted lines say their number, a file that cannot be read says so, code grows with larger text. Not heard with a real screen reader |
| 56 | Try the published action after the update | Plan | Codex wrote the trial, Claude reviewed and ran it | All three cases passed on GitHub with a stand-in for the API: a contract with a known bug, a file without functions, and an import path with a space. A real API was not tried |
| 53 | Three small gaps from Codex's review | Plan | Claude fixed them, Codex reviewed them | All three were real. Slither now also checks files without function bodies, import paths with spaces compile, and setup rebuilds a search index whose database is missing. In version 1.0.0 since 30 December |
| 52 | List the action on GitHub Marketplace | Plan | Owner | [Live](https://github.com/marketplace/actions/cassandra-smart-contract-audit) since 30 December, under Security and Code quality |
| 55 | README for people who have never seen the project | Plan | Codex drew the steps, Claude recorded the demo and reordered the page, Gemini reviewed it | A recording of the real demo, an animated drawing of the steps, new screenshots, and how to run it before the long results |
| 54 | Make the website faster | W1 | Claude | On a simulated slow phone the first view shows after 1.1 to 1.4 s, before 4.3 s. Not measured on a real phone |
| 50 | Fixes from the audit of 29 December | Plan | Claude and Codex wrote them, Gemini and Claude reviewed them | Seven points, all in version 1.0.0 |
| 36 | Release version 1.0 | Plan | Gemini drafted the notes, Claude corrected and published them | [v1.0.0](https://github.com/25Pradnyesh/Cassandra/releases/tag/v1.0.0) |
| 12 | Make the repository public | Plan | Owner decided, Claude checked and did it | Public since 29 December. The whole history was searched for passwords and keys first: none |
| 37 | Accept an API as well as a signed-in command line tool | Plan | Codex wrote it, Gemini and Claude reviewed it | `CASSANDRA_API_URL` and `CASSANDRA_API_KEY`. Tests check that the key stays out of errors and out of Slither, Foundry and git. Tried with a stand-in for the API only |
| 44 | Run on pull requests with a GitHub Action | Plan | Codex wrote it, Gemini and Claude reviewed it | [Guide](github-action.md). It ran on a pull request on GitHub with a stand-in for the API, and GitHub accepted the SARIF upload. A real API was not tried |
| 32 | Prepare the Linux try | Plan | Gemini checked the README, Claude fixed it | Install steps for a fresh Ubuntu. On Linux the search model now runs on the CPU, which saves about 3 GB of downloads |
| 28 | Measure the version that reads imports | Evals | Gemini and Codex audited, Claude did one audit and checked the matches | 28 of 35 found before the fix, 2 of 35 reported after it, both still in the code |
| 42 | Follow linked library folders (pnpm) | PRD | Codex wrote it, Gemini and Claude reviewed it | Links are followed when they stay inside the project |
| 50 | Engine fixes from the audit of 26 December | Plan | Codex wrote them, Claude reviewed and shortened them | Settings files saved by PowerShell, hostile settings files, exit code of a failed audit, no second Slither run that must fail again, no Slither left running on Linux, the real cause when a Codex call fails |
| 50 | Web fixes from the audit of 26 December | Plan | Gemini wrote them, Claude reviewed them | The page compares quotes by the engine's rule (both agree on 20,000 random pairs), big reports open faster, hidden characters and report files have tests. The unused exploit checker is gone |
| 41 | Keep past reports on the local page | W2 | Codex wrote it, Gemini and Claude reviewed it | The latest 20, to open or delete |
| 31 | Independent review of the import code and the server | Plan | Codex reviewed twice, Claude fixed | First round: ten faults, all fixed. Running the 28 real projects then showed four kinds of project that stopped Slither. Codex reviewed that fix too: five of six points fixed, the sixth does no harm |
| 29 | Check the 78 other findings on the fixed contracts | Evals | Claude | A random 20 read: 6 real, 9 minor, 3 wrong, 2 cannot be decided. No second reader |
| 30 | Look into the 10 missed bugs | Evals | Claude | [Causes](../src/cassandra_audit/evals/README.md#why-10-bugs-were-missed). Also found that the fixed files gave hints; the download script now removes them. No prompt change yet |
| 33 | Check that the published result files may be shared | Plan | Claude | The real-contract file quotes no code. The `dev` and `holdout` files quoted up to half of some small contracts without a clear licence; now they give line numbers only. Older commits still hold the quotes, see 49 |
| 49 | Blank the quoted contract code in older commits | Owner's decision | Claude | All 149 commits kept, with the same dates, authors and final files. Six old versions of three score files hold empty quotes now. Commit IDs changed from the first of them on |
| 40 | Show the steps of a page audit, and a Stop button | Plan | Codex | A real audit was stopped during its model call: its 18 extra processes ended at once and no report was saved |
| 38 | One command to install, page included | Plan | Codex | `uv run cassandra setup`, then `audit`, `serve`, `check` and `doctor` |
| 34 | Files that a public project needs | Plan | Claude | `SECURITY.md` and `CONTRIBUTING.md` |
| 35 | Last check for secrets and personal details | Plan | Claude | Files, all commits, commit messages, image data and build runs are clean. One problem is outside the files, see 47 |
| 50 | Even out the phone layout of "How it works" and "Limits" | W1 | Claude | Live. Viewed at 360 and 400 pixels wide in a browser, not yet on a phone, see 46 |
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

## Rules
- Two agents never edit the same files at once. Each Codex job gets its own clone.
- Agents do not commit. Claude makes one commit per finished piece and pushes it.
- No commits while `cassandra_audit.evals` runs: its `--resume` needs the same commit.
- Version 1.0.0 was updated on 30 December, shortly after it was listed on the Marketplace, while nobody was known to use it. Since 1.1.0 a published version is not changed any more: every fix gets a new number.
- Watch the quota: a full audit is about 35,000 input tokens.
