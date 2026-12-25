# Who does what

Updated 2026-12-25. Target: version 1 on 31 December.

- **Claude** leads: it does the important tasks, writes the briefs, reviews every diff, runs every test and makes the commits.
- **Codex** (`gpt-6.2-sol`, medium effort, never an Astra model) does well-defined engine tasks, each in its own clone.
- **Gemini** (`gemini-4-hydrogen-medium`, read-only) designs screens and words. Claude builds and tests them.
- **Owner** decides what is marked "Owner" below.

## Left before anyone can use it

Today a stranger cannot use Cassandra: the code is private, and the public site only shows saved reports. "Version 1" below
means that a stranger on Windows or Linux can install it from the README, audit their own contract with their own AI login, and
see what was not checked. In order:

| # | Task | Who | Done when |
|---|---|---|---|
| 28 | Measure the version that reads imports | Claude runs, Gemini audits, owner agrees to the usage | The buggy and fixed real contracts have run inside their full projects, and the README shows the score next to the old one |
| 31 | One careful review of the import code and the server | Codex, when its limit resets | Every fault it proves is fixed and has a test |
| 32 | Full audit on Linux, and on a Mac if someone has one | Claude, a Mac owner | One real audit from a fresh clone on each. A system that was not tried is named in the README |
| 46 | Try the site and the local page with a screen reader and on a real phone | Claude, owner for the phone | Both pages can be used from start to report; load time on a phone is measured |
| 47 | Get rid of the old commits that GitHub still keeps | Owner agrees, Claude does it | GitHub still serves commits from before the email change to anyone who can see the repository and has their ID. Going public would show a private email address. Way out: push the same commits to a new repository and keep the old one private |
| 12 | Make the repository public | Owner decides, Claude does it | Task 47 is done. The site no longer says "The code is not public yet", a stranger's clone works, and private vulnerability reporting is switched on (`SECURITY.md` relies on it) |
| 36 | Version 1.0 release | Claude, after 12 | Version number, tag and release notes with the known limits |
| 11 | Two-minute demo video, on hold | Owner decides | [Script by Gemini](proposals/demo-script.md) needs new scenes. It does not block the release |

28 is about quality. If it is late, version 1 can still ship, with that limit written in the README.

## Left to reach its full potential, after version 1

| # | Task | Why it matters |
|---|---|---|
| 37 | Accept an API key as well as a signed-in command line tool | Today a user needs a Codex, Gemini or Claude login on their computer |
| 38 | Install with one command, page included | Today it takes uv, Node, a clone and several commands |
| 39 | Audit a whole project in one run | Today only the named contract is audited, and bugs that span contracts can be missed |
| 40 | Show progress, and allow cancelling | A page audit takes minutes and shows only a clock |
| 41 | Keep past reports on the local page | Only the latest one is kept, and a restart loses it |
| 42 | Follow linked library folders (pnpm) | Their imports are reported as not found |
| 48 | Try two prompt ideas from the missed bugs: look for the same flaw in sibling functions, and ask what a function fails to check | Could find more bugs, or add false alarms. Needs contracts that did not suggest the ideas, and AI usage |
| 43 | Check contract-level code: state variables and inheritance | The report lists them as not proven |
| 44 | Run on pull requests (GitHub Action, SARIF output) | Teams want findings where they review code |
| 45 | Hosted version, where a visitor audits without installing | The only way for people who do not use a terminal. It needs accounts, limits, isolation, privacy terms and money for models and servers, so the owner decides first |
| 10 | Confirm findings with a working exploit (E8, V10) | Postponed by the owner until after version 1. Blocked: the model provider's safety filter refuses it without approved access |

## Waiting for the owner

- 28: may it use about half of a Gemini week, or more?
- 47: may Claude create the new repository?
- 12: when may the code go public?
- 46: a look at the site on a real phone.
- 45: is a hosted version wanted, and with what budget?

## Done

| # | Task | PRD | Who | Result |
|---|---|---|---|---|
| 29 | Check the 78 other findings on the fixed contracts | Evals | Claude | A random 20 read: 6 real, 9 minor, 3 wrong, 2 cannot be decided. No second reader |
| 30 | Look into the 10 missed bugs | Evals | Claude | [Causes](../src/cassandra_audit/evals/README.md#why-10-bugs-were-missed). Also found that the fixed files gave hints; the download script now removes them. No prompt change yet |
| 33 | Check that the published result files may be shared | Plan | Claude | The real-contract file quotes no code. The `dev` and `holdout` files quoted up to half of some small contracts without a clear licence; now they give line numbers only. Older commits still hold the quotes |
| 34 | Files that a public project needs | Plan | Claude | `SECURITY.md` and `CONTRIBUTING.md` |
| 35 | Last check for secrets and personal details | Plan | Claude | Files, all commits, commit messages, image data and build runs are clean. One problem is outside the files, see 47 |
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
- Agents do not commit. Claude makes one commit per finished piece and pushes it to the private repository.
- No commits while `cassandra_audit.evals` runs: its `--resume` needs the same commit.
- Watch the quota: a full audit is about 90,000 input tokens.
