# Evals

```
uv run python scripts/fetch_benchmark.py          # once: downloads the data, rebuilds the manifest
uv run python -m cassandra_audit.evals --auditor slither|cassandra --split dev|test|fresh|holdout|holdout2|logic [--limit N] [--jobs J] [--resume] [--judge N]
```

Results go to `results/<auditor>-<split>.json` (`-limitN` is added for partial runs). `--resume` keeps finished cases, reruns errors, and
refuses to mix commits or models. It cannot see uncommitted edits, so commit before a long run.

## Slither baseline

Slither 0.11.6, 2026-12-22, `--jobs 6` on one laptop shared with other work.
Commands: `python -m cassandra_audit.evals --auditor slither --split dev --jobs 6` and the same with `test`.

| | dev | test |
|---|---|---|
| Cases (buggy + clean) | 16 + 4 | 125 + 12 |
| Recall, right class | 10/17 = 0.588 (95% CI 0.36-0.78) | 92/125 = 0.736 (0.65-0.81) |
| Recall, right class and place | 10/17 = 0.588 (0.36-0.78) | 88/125 = 0.704 (0.62-0.78) |
| Clean controls flagged | 2/4 = 0.50 (0.15-0.85) | 4/12 = 0.33 (0.14-0.61) |
| Findings: match label / unlabelled / on clean | 12 / 93 / 3 | 108 / 378 / 4 |
| Precision range | 0.11-0.97 | 0.22-0.99 |
| Cases with an uncovered surface | 100% | 100% |
| Crashes (scored as misses) | 0 | 3 |
| Seconds per case, mean / p95 | 16.6 / 23.0 | 13.5 / 22.8 |

Recall per class on test, right class then right class and place: reentrancy 26 and 26 of 28;
unchecked calls 46 and 46 of 47; access control 10 and 7 of 15; time manipulation 4 and 3 of 4;
bad randomness 3 and 3 of 7; denial of service 1 and 1 of 5; other 2 and 2 of 2; arithmetic 0 of 13;
front running 0 of 3; short addresses 0 of 1. Slither has no detector for the last three. The overall
number is mostly reentrancy and unchecked calls (75 of 125 labels), so compare auditors per class.

The three crashes are Slither bugs on code that solc accepts: `Request[2**64]` as an array type, and
`(bool success, ) = x.call...` under solc 0.4 (two reentrancy files). With `--json` Slither prints no message for them.

Judge check, from the dev run with `--resume --judge 5` (14 LLM calls, gpt-6.2-sol, medium effort):
it called 4 of 5 gold labels real and 4 of 4 planted false claims unreal. The gold label it disputed is
a reentrancy in an owner-only function. It called 1 of 5 sampled unlabelled findings real. These samples
are too small to turn the precision range into one number.

## Cassandra against Slither

**Newest version, 36 contracts it had never been run on (`holdout2`)**

gpt-6.2-sol at medium effort, one run, 2027-01-02, commit `bfc78d6`. All 36 are buggy, so this set says nothing about false alarms.

| Tool | Bugs found, right class | 95% CI |
|---|---|---|
| Slither, all alerts | 30 of 36 | 0.68–0.92 |
| **Cassandra** | 27 of 36 | 0.59–0.86 |
| Slither, low-severity alerts hidden | 26 of 36 | 0.56–0.84 |

- Only Cassandra found 6 bugs, only Slither 9. Without Slither's low-severity alerts: 6 and 5. Slither crashed on one contract, which counts as a miss.
- Cassandra's 9 misses: 3 reported in the right place under another class, 5 dismissed or filed as notes because the contract as
  written can never receive or hold the money, 1 filed as a note for another reason. In all 9 the judge had an alert of the right
  class: it rejected 6 and made 3 a note. So its strictness costs bugs here. By the label these are misses, whether or not the judge was right.
- Mean input per audit: 36,793 tokens (29,733 to 73,203). Raw reports: `results/cassandra-holdout2.json`, without the quoted code.

**24 contracts that were unseen in the first run (`holdout`)**

| Tool | Bugs found, right class | Clean contracts flagged | Clean flagged, counting minor remarks |
|---|---|---|---|
| Slither | 11 of 12 (95% CI 0.65–0.99) | 4 of 12 (0.14–0.61) | 4 of 12 |
| **Cassandra**, 23 December, five agents | 12 of 12 (0.76–1.00) | 1 of 12 (0.02–0.35) | 5 of 12 |
| **Cassandra**, repeated 2 January, six agents and newest prompt | 12 of 12 (0.76–1.00) | 1 of 12 (0.02–0.35) | 8 of 12 |

One run per contract and version, 24 contracts picked by hash before the first run. The repeat shows that the newer prompt did not get worse
on these contracts. It is not a fresh test, because they had been used once. More clean contracts now carry a minor remark: 8, before 5. **This does not show that Cassandra beats Slither:**
- The two tools differ by one bug, and all the intervals overlap.
- Cassandra now files minor remarks as notes, which are not counted as flags. Slither has no such pile: all 4 of its
  flags are low severity. Hide its low-severity alerts and it scores 11 of 12 bugs and 0 of 12 clean flagged.
- Cassandra reads Slither's alerts. In December one of its 12 bugs came only from a Slither alert it passed on. In the repeat an agent reported all 12.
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

Cost: 1.93M input tokens for dev (20 contracts), 1.44M for fresh (16). Mean time 77 s and 87 s per contract
with 4 jobs. No errors. Rebuild the site's copy with `python scripts/site_results.py`.

Holdout run: 2.16M input tokens for 24 contracts, mean 77 s with 4 jobs, no errors, commit `6b64453`. Right class and
place: Cassandra 12 of 12, Slither 10 of 12. The severity cut for Slither was looked at after the run, not planned.
Both `dev` and `fresh` were used to tune the current judge, so only `holdout` is a fair test of it, and it is now used up.
The older version never ran on `holdout`, so the drop in false alarms is not measured like for like.

Repeat of 2 January: commit `bfc78d6`, 0.81M input tokens, mean 33,620 per contract (26,454 to 67,605), mean 91 s. Right class and place 12 of 12.
Audits cut off by the plan's usage limit were run again, finished ones were not. Both flags on clean contracts are on the same one. Raw reports:
`results/cassandra-holdout-six-agents.json`, without the quoted code.

`data/fresh` holds 8 pairs: a clean contract and the same contract with one planted bug. "Clean" is the
author's judgement, so a finding there may be a real issue the author missed. The labels were fixed before the run.

## What the numbers mean

- **Recall** counts labels per case and class. If a file has several labels of one class, one hit is
  enough. "Place" means a line within 3 of a label, or the same function.
- **Unlabelled findings** on buggy files are not called false: SmartBugs usually labels one bug per
  file. The precision range counts all of them as wrong, then all as right. `--judge N` asks an LLM
  about N of them and first tests the judge on up to 5 gold labels and 5 false claims. When it judges
  Cassandra, it is the same model family as the auditor, so expect it to be lenient.
- **False-positive rate** is the share of clean controls with any finding that is not rejected or a note.
  Crashed controls are left out of it and counted under errors.
- **Error** means the audit crashed or any agent failed after retries (for example, quota ran out). The
  case scores as a miss even if other agents found something, and `--resume` runs it again.
- **Uncovered** means at least one surface was reported as not checked, or the audit crashed. Since the
  contract-level row was added (after the holdout run), nearly every contract counts as uncovered. On 31 December
  the row was replaced: agents must now quote that code.
- A function with an empty body has no line to quote, so it shows as not proven (2 holdout contracts).
- Slither's detector-to-class table is `DETECTORS` in `slither.py`. It was fixed before the first run.

## Data

v1 is SmartBugs Curated: it is the only candidate with small files, one compiler call per case and
line labels in the classes of `BugClass`. Checked at the source on 2026-12-22:

| Dataset | Commit | Size | License | Why (not) v1 |
|---|---|---|---|---|
| [SmartBugs Curated](https://github.com/smartbugs/smartbugs-curated) | `230e649` | 143 contracts, 10 classes | Apache-2.0 for the repo; its README says contracts "retain their original licenses" | chosen |
| [SolidiFI-benchmark](https://github.com/DependableSystemsLab/SolidiFI-benchmark) | `72ab2fc` | 350 buggy files (50 x 7 types), 9369 injected bugs per its README | MIT text, plus a note that the Etherscan originals keep their own licenses | bugs are injected snippets, easy to spot; good second set for recall |
| [DeFiHackLabs](https://github.com/SunWeb3Sec/DeFiHackLabs) | `e2bcc1b` | 947 incidents per its README | Apache-2.0 for the repo; 874 SPDX tags under `src` say UNLICENSED | exploit scripts against chain forks, no victim source or line labels |
| [EVMbench](https://github.com/openai/frontier-evals/tree/main/project/evmbench) (now kept at [paradigmxyz/evmbench](https://github.com/paradigmxyz/evmbench)) | `b78dab1` | 40 audits, 118 vulnerabilities in the configs | Apache-2.0; audited code is cloned from separate repos at build time, licenses not checked | closest to real audits, but needs Docker, Foundry and whole projects; the v2 target |

**License.** The SmartBugs contracts have no clear license, so they are not in this repo. The script
downloads the pinned commit to `data/cache/` (gitignored). `data/benchmark/manifest.json` holds only
paths, class labels, line numbers and the split. Nothing from the dataset is executed; it is only
compiled by solc.

**Split.** 157 cases. `dev` is 16 buggy and 4 clean, stratified by class; `test` is the rest. Order
inside a class is by hash of the path. The single short-address case is in `test`. SmartBugs has no price-oracle
case, so recall for that class is unmeasured. The 143 files become 141 cases, because two pairs are the
same code once annotations and names are gone. One pair carried two different labels and keeps both.
Many other files are close relatives (forks of the same honeypot), so real variety is lower than 141.

**Leaks.** An auditor gets `data/cache/benchmark/<hash>.sol`. All comments are blanked, and
identifiers that describe the bug (`Reentrancy_insecure`, `IntegerOverflowAdd`, `DosGas`) are renamed;
line numbers do not move. Names chosen by real deployers (`random`, `Lottery`) stay. Two leaks remain:
these contracts are famous and probably in LLM training data, and an auditor that can read the disk
could open the labels next door.

**Clean controls.** `data/benchmark/clean/` has 16 contracts written for this project (not taken
from any dataset), each a safe counterpart of one class with its safety argument in the first line,
which is stripped like any comment. They count as clean for the classes in `BugClass`, by construction
and one author's review, not by proof or outside audit. They use Solidity 0.4 like the buggy files,
so the version is no hint. They are small, so the rate says little about large projects.

## Proof of checking

`uv run python -m cassandra_audit.evals.proof --arms claim,proof` (30 model calls, about 420k tokens, 90 s). This is the first version of the
check, one quote per function. Its raw data is `results/proof-of-checking.json`; the newer rule is in the next section.

A worker may only call a function checked if it quotes a full line from inside its body, and plain code
finds that quote at that line of the original file. Otherwise the report says NOT PROVEN. The test
silently damages the source on its way to one worker (3 dev contracts, 26 functions, one worker each,
gpt-6.2-sol at medium effort, one run, 2026-12-22) and counts lost functions still reported as checked:

| Damage | Lost | Agent's word | Verified quotes |
|---|---|---|---|
| second half cut off | 14 | 0 | 0 |
| body replaced by `// ...` | 10 | 7 | 0 |
| body emptied | 10 | 10 | 0 |
| only the first body line kept | 10 | 10 | 6 |
| **total** | **44** | **27** | **6** |
| healthy code wrongly doubted | 0 of 26 | 0 | 0 |

- Most of the gain comes from asking: with the quote rule in the prompt, agents claimed 10 of the 44.
  The check in code then stopped 4 of those 10.
- Partial loss gets through, because the agent can quote the line that survived.
- A real quote shows the agent had the line, not that its reasoning is right. This is not a bug-finding score.
- Run before modifiers were added to the function list; a rerun will count more than 26 functions.
- The damage is artificial and the same 26 functions are reused, so the 44 are not independent.
- A harness that compares what it sent with the file would catch this damage without a model. Quotes
  also cover loss after that point, which this test does not measure.
- Related work: Plamen records the guard behind a "safe" verdict and fuzzes it; Code-Augur
  (arXiv 2606.18619) turns such assumptions into assertions; Cisco's Foundry checks quotes for
  the bugs it reports.

## Every state write and external call

`uv run python -m cassandra_audit.evals.proof --arms proof,effects` (30 model calls, about 420k tokens; `--skip 3` takes the
next three contracts). Raw data: `results/effects-check.json`, without the quoted code. gpt-6.2-sol at medium effort, one
run, 2027-01-01.

Slither lists the state writes and external calls of the original file. A function is only checked if the agent quoted a
line of each. A function with none of them, and without internal or library calls, must have its return lines quoted.
The agent is told the rule but not which lines are missing. Both rules ran on the same day:

| Damaged functions still reported as checked | One quote | Writes and calls | Writes, calls and return lines |
|---|---|---|---|
| the 3 contracts above | 6 of 44 | 2 of 44 | 0 of 44 |
| 3 other dev contracts | 5 of 25 | 1 of 25 | 1 of 25 |

| Undamaged functions not accepted | One quote | New rule |
|---|---|---|
| the 6 contracts above | 1 of 43 | 1 of 43 |
| 6 longer contracts from real projects | 0 of 168 | 1 of 168 |

- The rule was designed after reading the misses on the first 3 contracts, so 0 of 44 is not a fair test. The other 3 are better evidence, but small.
- All misses are functions of which only the first body line was left. The last one is a modifier with a single `require`: nothing to ask for.
- The first version asked for the return line of every function without a write or external call. It doubted 2 more of 129 functions
  in 4 longer contracts than one quote did, both in LiquidRon and only for a `return` line. We narrowed it and ran everything again. LiquidRon and Curves are in both
  runs, the other 4 of the 6 were new. The first version's rows are in the data file.
- The one function doubted in the 6 longer contracts had a quote that did not match the file, not a missing line.
- "Writes and calls" is computed from the same answers as the last column, not from a run of its own.
- On the longer contracts agents wrote 44% more output tokens (21,541 against 14,974); input stayed the same.
- The longer contracts were run with one agent each by a script that is not in the repository.
- The rule shows which lines an agent quoted, not that it understood them.

**With guards and every state variable, 2 January.** 10 contracts of `holdout2`, gpt-6.2-sol, one run. All rules are computed from the
same answers. Raw data: `results/guards-check.json`.

| Damaged code still reported as checked | One quote | Writes and calls | Rule of 1 January | Newest rule |
|---|---|---|---|---|
| Functions with one body line left | 21 of 30 | 7 of 30 | 5 of 30 | **5 of 30** |
| Functions with an empty body | 0 of 30 | 0 of 30 | 0 of 30 | 0 of 30 |
| Contracts whose state variables were partly removed | not comparable | not comparable | 15 of 15 | **0 of 15** |
| Undamaged functions not accepted | 3 of 95 | not computed | 5 of 95 | 6 of 95 |

- Asking for every state variable closed that gap. Asking for guards caught nothing more on these contracts.
- The 5 that passed are modifiers and short functions whose one surviving line is all that the rule asks for.

## Claim checker

`uv run python -m cassandra_audit.evals.claims` (36 model calls, about 490k input tokens; `--reuse` keeps the saved
audits). Results are in the main README, raw data in `results/claim-checker.json`.

- Same 3 dev contracts as the proof test, 27 functions. Each was audited whole, with half the bodies replaced by
  `// ...`, and with half emptied; with and without the sentence asking for quotes. One run, so the 61 and 20 are not independent.
- "Proven" means the quote is inside the named function and not also elsewhere in the file, unless the report gives the
  right line number.
- The first pass verified 55 of 61. The six misses were functions named in other words ("Payable fallback").
  We fixed the name matching and read the same saved reports again, so 61 of 61 is on data we had looked at.
- Quotes of damaged code were `// ...` or empty, so they had nothing to match.

The numbers above were read with the prompt used before the Pashov run below. That run changed the prompt and the matching
of short quotes; the new matching changes none of the saved quotes, and the new prompt was not run on these 18 reports.

## Pashov's auditor

Its skill at commit `e0a38a6`, on `examples/Treasury.sol` without the first line, which says what is wrong with the file.
Evidence is in `results/pashov-auditor/`: the 12 raw answers, the report, and three reads by the claim checker.

How this differs from a normal run:

- Codex refused the skill's workflow, because it asks agents for exploit paths. The 12 agents ran on Claude Sonnet 5.6.
- We built the input files by hand, then gave the agents the skill's prompts, without the paragraph it says to leave out
  when memory is off. A 13th agent, not told about the claim checker, did the merge and wrote the report. It wrote two of
  the three code diffs itself from the agents' text, so those quotes come from the merge step.

What the report taught us about our own checker, all fixed:

- One proven claim about `draw` hid an unproven one. The output now lists both.
- `delete players` was read as a single name, so a true quote was called misplaced.
- One of the first two reads missed the `setFee` lead and said the report "only mentions the name". The prompt now asks
  for leads too. Three later reads all found it and agree on 8 of 9 functions; they differ on `withdrawSafely`.

The fixes were made after seeing this report, so it is not an independent test of them. Two claims of the same bug class
on one function still share a line: the lead about a winner who rejects ETH has no quote, and is hidden by the proven
claim about the player list.

## Money logic set

`data/logic`: 10 contracts with one planted money logic bug each and 10 clean twins, for the class `accounting`. A
separate Claude agent wrote them on 23 December while the lead added the auditor's money logic agent. Neither saw the
other's work, and the set was committed before any run. All 20 compile, and a Foundry test per pair showed the wrong
amount on the buggy one and the right amount on the twin.

| Tool | Bugs found, right class and place | Same, after reading each hit | Clean twins flagged |
|---|---|---|---|
| Slither | 1 of 10 (95% CI 0.02-0.40) | 0 of 10 | 7 of 10 (0.40-0.89) |
| **Cassandra** | 8 of 10 (0.49-0.94) | 7 of 10 (0.40-0.89) | 4 of 10 (0.17-0.69) |

Cassandra run: 2026-12-24, commit `7240830`, 20 contracts, one run, 2.14M input tokens, mean 116 s with 4 jobs, no errors.

Column two is the scoring rule fixed before the run. Column three was read by hand by Claude after the run:

- `458a7364ee`: the finding that counts is about `transfer`, and overlaps the planted lines in `redeem`. The planted bug
  is in the report, but as a note.
- `3ab4ff139c`: Slither's hit is a rounding alert in the right function. It also raises it on the clean twin.
- The two misses, `2b3c638a5c` (overpayment kept) and `d2bbd9c695` (renewal forfeits paid time), are also in the report
  as notes. In all three the user loses their own money, and the judge files harm to only the caller as a note.
- Of the 4 flagged twins, three are about rounding (one of them also about overflow at huge scores). The fourth,
  `f74fec5955`, says that transferred vouchers cannot be redeemed. The code does that, so this twin is probably not
  clean. The label stays as it was.
- Counting notes too, Cassandra's own agents raised something on 7 of 10 twins, or 8 with Slither's alerts.

The set is now used up. A change to the judge's rule for notes needs new cases to test it.

**Older set, checked for harm.** `dev` again with six agents (`results/cassandra-dev-six-agents.json`): 14 of 17 bugs, right
class (0.59-0.94), and 0 of 4 clean flagged, against 12 of 17 and 1 of 4 before. One reentrancy bug found before was
missed this time. The judge changed between these runs as well, `dev` was used to tune it, and the intervals overlap, so
this only says that nothing got clearly worse. `fresh` and `holdout` were not run again.

"Cases with an uncovered surface" was near 100% by design in this run: reports listed state variables and other code
outside functions as unproven. Since 31 December agents must quote it.

Slither's `locked-ether` and `divide-before-multiply` count as `accounting`. That was decided before this run.
Both sides are written by AI models and each bug is planted, so this is easier than real code.

## Real audited contracts

### With imports, 26 December

`uv run python scripts/fetch_projects.py`, then `uv run python -m cassandra_audit.evals.real --projects`.
The same 28 files and 35 bugs as in the first run below, now inside their projects, so Slither and the agents can follow imports.
Gemini ran out of allowance, so the models shared the files by length. One finished run per file and version.

| | Before the fix: found | After the fix: still reported |
|---|---|---|
| All 28 files | **28 of 35** (80%, 95% CI 0.64-0.90) | **2 of 35** (0.02-0.19) |
| 21 shorter files, `gemini-4-hydrogen-medium` | 20 of 24 (0.64-0.93) | 1 of 21 (0.01-0.23) |
| 7 longest files, `gpt-6.2-sol`, medium effort | 8 of 11 (0.43-0.90) | 0 of 11 (0.00-0.26) |
| 3 files that Gemini audited only before the fix | (counted above) | 1 of 3: `Curves` and `ValidateLogic` by Codex, `ProfitManager` by `claude-sonnet-5-6` |

- **Compared with the first run:** Gemini on the same 21 files found 20 of 24, before that 18 of 24. New are `Curves` H-02 and
  `PanopticVaultAccountant` H-02, nothing was lost. The intervals overlap. On the 7 longest files the model changed too, so 8 of 11
  against 4 of 11 (3 of them in failed audits) compares two things at once. The judge and the parsers also changed between the runs.
- **Both bugs reported after the fix are still in the code.** `FeeSplitter` H-04: the fix adds `onlyOwner`, but that modifier, in the
  imported `Security.sol`, compares and never reverts. `Curves` H-02: the fix skips transfers while the holder fee is zero.
- **Missed (7):** `YieldAccount` H-06, `Liquidate` H-03, `IsolateLogic` H-07, `ValidateLogic` H-02, `VaultLogic` H-03, `Cred` H-03, `Ln` H-03.
  The first six were missed in the first run as well.
- **Other findings:** 150 findings were called bugs before the fix and 127 after it. On fixed files that is 2.2 per Gemini audit
  and 9.1 per Codex audit. They were not read, so how many are right is not known.
- A model matched findings to bugs. Claude read all 30 matched findings, compared 12 of them with the auditors' text (the 8 of Codex,
  the 2 after the fix and the 2 new ones of Gemini) and 10 with the code as well, and changed none. No second person checked this.
- Slither failed on 3 of the 56 projects (`GaugeFactoryCL` twice, `IsolateLogic` after the fix).
- Two audits were repeated because the import reader had a fault, which was fixed. Audits cut off by a usage limit were repeated too.
- The hints in the fixed files were removed before this run.

Reports: `results/cassandra-real-gemini-imports.json`, `-codex-imports.json` and `-claude-imports.json`, without the quoted lines.

### Each file alone, 24 and 25 December

`uv run --with pyyaml python scripts/fetch_real.py`, then `uv run python -m cassandra_audit.evals.real`.
28 files from 16 real audits in EVMbench, with 35 high-severity bugs that human auditors confirmed. The rule was fixed
before any run: every bug whose official fix changes exactly one Solidity file. Each file is audited alone, without the
rest of its project, before and after the fix. Model: `gemini-4-hydrogen-medium`, one finished run per file, 24 and 25 December.

| | Before the fix: found | After the fix: still reported |
|---|---|---|
| All bugs, a failed audit counts as not found | **22 of 35** (63%, 95% CI 0.46-0.77) | |
| Only files whose audit finished (26 of 28 each) | 22 of 32 (69%, 0.51-0.82) | **0 of 32** (0.00-0.11) |
| Findings called bugs, all files | 98 | 78 |

**The fixed files gave hints, found on 25 December after the run.** 27 of the 28 fixed files carry a benchmark marker in a
comment, and no buggy file does. Two of them, `TempoStreamChannel` and `StablecoinDEX`, also say "PATCHED VERSION" and list what was
fixed. The model saw these comments. Without those two files the result is 0 of 29 (0.00-0.12). In the other files the marker may still
have made it more careful or less, so read the right column as weak evidence. The column on the left is not affected.
`fetch_real.py` now empties these comments.

- Of the 22 bugs found, 21 also have a finished audit of the fixed file, and none was reported again. So the findings
  follow the code. That matters because these audits are public and the model may have seen the answers.
- **Other findings.** Fixed files still got 78 findings called bugs, 3 per audit. See the next section for a sample of 20.
- A model matched findings to bugs. Claude then read all 22 matches, the reports of all 10 misses and the findings on the
  fixed files, and changed none.
- Four audits failed: `Ln` and `Float128` before the fix, `Ln` and `PanopticVaultAccountant` after it, the last one three times.
  The model tried to use tools, so its answers were thrown away. Attempts that our settings had blocked no longer cost the answer.
- Slither ran on only 1 of the 28 files, because the others import code that was not there. The agents did not see that code either.
  Following imports was added after this test, so these numbers do not measure it.
- One miss, `Curves` H-02, is described by the auditors as a flaw in another file. It stays a miss.
- In two of the misses (`YieldAccount`, `ValidateLogic`) Cassandra reported nothing at all.
- Audits that failed, mostly at the plan's usage limit, were run again. Finished ones were never repeated.

`results/cassandra-real-gemini.json` holds every report, without the quoted lines of the audited code.

### How many of the other findings are right (first run)

20 of the 78, drawn at random (seed 29) before any was read. Claude read each against the code, and looked up callers in other
files where the answer depended on them. There was no second reader.

| Verdict | Findings | Meaning |
|---|---|---|
| Real | **6 of 20** (30%, 95% CI 0.15-0.52) | The flaw and the harm hold. Human auditors confirmed the flaw behind two of them as high |
| Minor | 9 of 20 (0.26-0.66) | The code does that, but it needs a trusted owner, an extreme number or an unusual setup, or it does little harm |
| Wrong | 3 of 20 (0.05-0.36) | Cannot happen. Two are prevented by code in another file, one needs code that does not exist |
| Cannot tell | 2 of 20 (0.03-0.30) | Depends on how the contract is deployed |

So on this sample about one finding in three matters. The severity is no reliable guide: of the 7 marked high, 3 were real.
Every verdict with its reason: `results/real-findings-read.json`.

### Why 10 bugs were missed

This is about the first run. Four of them were found in the second: `Curves` H-02, `PhiFactory` H-01, `Vault` H-02 and `PanopticVaultAccountant` H-02.

None was found and then thrown out by the judge. In 9 of the 10 the agents had proven, with real quotes, that they read the function
with the bug: **"checked" does not mean the bug would have been seen.** In the tenth the flaw is a function that is missing.

| Cause | Bugs |
|---|---|
| The harm is only visible in another file (3) | `YieldAccount` H-06, `ValidateLogic` H-02, `Curves` H-02 |
| Everything needed is in the file, but no agent saw it (5) | `Liquidate` H-03 (wrong cap), `IsolateLogic` H-07 (nobody checks who the caller is), `VaultLogic` H-03 (a field is not cleared), `Cred` H-03 (an entry is set to 0, not removed), `PhiFactory` H-01 (the chain id is read and ignored) |
| Close, but not the same bug (2) | `Vault` H-02 (the same unsafe cast was reported in `_transfer`, not in `_burn`), `PanopticVaultAccountant` H-02 (right line, opposite harm) |

- Reading imports can help with `Curves` H-02 only. The other two need the files that *use* the contract, so they need a
  whole-project audit.
- `PhiFactory` H-01 was found in one later run with imports. One run does not show that imports were the reason.
- Two ideas for the prompt: when a flaw is found, look for the same pattern in sibling functions; and ask what each function
  *fails* to check or clear. Neither is in the prompt: these ten bugs suggested them, so they must be tested on others first.

## Judge order

Measured with `evals/judge_order.py`, last in commit `94f9d2a` (24 model calls, 348k input tokens). The 8 saved cases with the most
findings, 69 findings, judged three times. Status changes against the first run:

| | Changed | 95% CI | Of those, a different pick among duplicates |
|---|---|---|---|
| same order again | 1 of 69 | 0.00-0.08 | 0 |
| reversed | 3 of 69 | 0.02-0.12 | 2 |

Every change was between "bug" and "not a bug". The intervals overlap, so this shows no clear order effect, and a small one
is possible. The judge prompt was tuned on `fresh`, which supplies part of these cases.

**Since 2 January 2027** the judge always gets its findings sorted by line, so the order in which agents finish no longer
changes its prompt (`test_judge_reads_findings_in_one_order_and_returns_them_as_given`), and the script was removed. The
1 of 69 that changed with nothing changed is the model itself, and it stays.
