# Cassandra: Product Requirements Document

| | |
|---|---|
| Version | 1.1, 2026-12-23. Drafted by Claude, challenged by Gemini, corrected |
| Owner | 25Pradnyesh |
| Release target | v1.0 by 2026-12-31 |
| Status words used below | **Built** (in the repo, tested) · **Building** (started, not finished) · **Planned** · **Later** (after v1) |

## 1. Summary

Cassandra is an open-source AI auditor for Solidity smart contracts. Six specialist agents look for
different kinds of bugs in parallel, a judge tries to refute what they find, and the report says three
things most tools blur together: what was found, what was checked, and what was **not** checked.

An agent cannot just say "I checked this function". It must quote a real line from inside it, and
ordinary code compares that quote with the original file.

In the myth, Cassandra always told the truth and was never believed. This Cassandra shows its evidence.

**One line:** *AI audits you can check.*

## 2. Problem

Smart contracts hold money and are hard to change after launch, so bugs are expensive. Teams use three
kinds of help, each with a gap:

| Option | Strength | Gap |
|---|---|---|
| Human audit | Deep reasoning | Slow and costly, so often done once, late |
| Static analysis (Slither) | Fast, free, repeatable | Has no detector for some bug classes; many alerts |
| AI auditor | Reasons about logic, cheap | "No bugs found" may mean "looked and it is fine" or "never really looked" |

The third gap is the one Cassandra works on. We saw it in our own agents: when function bodies were
silently removed from the input, agents still reported those functions as checked (section 9.3).

## 3. Goals and non-goals

### Goals for v1
1. Audit one Solidity file end to end, with one command or from a local web page.
2. Never let a failure look like a clean result: failed agents, unread imports and unproven checks are visible.
3. Mark a bug **confirmed** only when an exploit test really ran and passed.
4. Publish measured results, including bad ones, that anyone can reproduce from the repo.
5. Be easy to try: a newcomer understands it in 20 seconds from the page, with real saved
   reports and no login; someone with a Codex login can run an audit in 10 minutes.

### Non-goals for v1
- Replacing a human audit, or giving any safety guarantee.
- Whole-project audits, proxies, or cross-contract reasoning over imported files.
- Languages other than Solidity.
- Accounts, payments, hosting other people's code, or scanning live on-chain addresses.
- Attacking anything: exploits run only on this computer against the supplied source.

## 4. Users

| User | Wants | Success looks like |
|---|---|---|
| **Solidity developer** (primary) | A quick second opinion before paying for an audit | Finds a real bug and knows what still needs a human |
| **Auditor** | Triage and a coverage map | Skips re-reading what has evidence, starts at the gaps |

### User stories
- US1. As a developer I give a `.sol` file and get findings with function, lines, severity and reason.
- US2. As a developer I can click a "checked" cell and see the exact line that supports it.
- US3. As an auditor I see at once which bug class × function pairs were not checked, and why.
- US4. As an auditor I can open a passing exploit test for a confirmed finding and run it myself.
- US5. As a curious reader I can break an agent on purpose and watch the report admit it.
- US6. As a researcher I can re-score the saved reports, or rerun the benchmark with one command.

## 5. Principles

1. **Evidence before claims.** A status word is earned by a check in code, not by a model's confidence.
2. **Gaps are results.** "Not checked" gets the same visual weight as "found".
3. **Plain code around the model.** Anything that can be verified without a model is.
4. **Contracts are hostile input.** Source is untrusted text and never gets tools, network or a shell.
5. **No invented numbers.** Every number in the README or site comes from a file in `results/`.

## 6. How it works

```mermaid
flowchart LR
  A[Contract .sol] --> B[Slither over MCP]
  B --> C[Planner]
  C --> W1[Reentrancy]
  C --> W2[Access control]
  C --> W3[Arithmetic]
  C --> W4[Calls and DoS]
  C --> W5[Manipulation]
  C --> W6[Money logic]
  W1 & W2 & W3 & W4 & W5 & W6 --> P[Quote check in plain code]
  P --> J[Judge]
  J --> X[Exploit writer + Foundry, planned]
  X --> R[Look up similar past bugs]
  R --> O[Report: findings, coverage, gaps]
```

Retrieval adds context to the report. It does not feed the agents today, so it cannot raise recall; V9 tests that.

| Part | Technology | Why this one | Status |
|---|---|---|---|
| Orchestration | LangGraph (parallel `Send`, retries, error handlers) | Failure routes are part of the graph | Built |
| Tools | Slither MCP tool on a staged copy | Works from any MCP client | Built |
| Hints | Slither | Free, deterministic, a fair baseline | Built |
| Evidence check | Own Solidity scanner + exact quote match | Catches invented checks; does not prove the whole body was read (9.3) | Built |
| Retrieval | bge-small + BM25 + reciprocal rank fusion, Qdrant | Best MRR of the four modes we measured | Built |
| Exploits | Foundry in a sandbox, shell access off | A bug that runs is not an opinion | Postponed until after v1 |
| Evals | SmartBugs Curated + clean controls | Labelled lines, one compile per case | Built |
| Fine-tuned triage model | Qwen2.5 1.5B–3B, QLoRA | Can a small free model do one agent's job? | Stretch, done: no, see [the result](../finetune/README.md#result) |
| Web | React, Lenis, GSAP + small local API | Report reader and demo | Built |

### Result states

| State | Rule |
|---|---|
| **Confirmed** | A Foundry exploit for this finding passed on the real contract **and** failed on a control (E8) |
| **Unreviewed** | An agent reported it, but the judge failed before ruling on it |
| **Unconfirmed** | The judge reviewed it and did not refute it; no exploit has passed |
| **Rejected** | The judge refuted it or marked it a duplicate; still listed with the reason |
| **Checked, quote verified** | At least one line from inside each body of the function matches the file word for word |
| **Not proven** | The agent claimed a check but its quote does not match |
| **Not checked** | The agent failed, skipped it, or the code was not read |

"Checked" means the agent had at least that line. It does not prove it read the rest, and never means "safe".

## 7. Functional requirements

Priority: **M** must for v1, **S** should, **C** could.

### 7.1 Audit engine
| ID | Requirement | Pri | Status |
|---|---|---|---|
| E1 | Accept one `.sol` file, or a folder whose contracts are audited one by one; list every function and modifier | M | Built |
| E2 | Run six bug-class agents in parallel, each over every function, modifier, constructor and fallback | M | Built |
| E2a | Check state variables and inheritance under one name per contract | S | Built. A verified quote shows the agent had the line. Its reasoning can still be wrong. |
| E3 | Retry a failed agent once, then report its classes as not checked and set `error` | M | Built |
| E4 | Accept a "checked" claim only with a verified quote | M | Built |
| E5 | Judge refutes or de-duplicates and never deletes; if it fails, findings are labelled unreviewed | M | Built |
| E6 | Read imports as background when they are in the project; list what was read, left out or not found | M | Built |
| E7 | Attach up to three similar past bugs | S | Built |
| E8 | Write a Foundry exploit per kept finding, with the compiler the contract asks for. First trial, 2026-12-23: 8 attempts, 0 confirmed; the model provider's safety filter refused 4 | M | Postponed until after v1, see question 5 |
| E8a | Confirm only if the exploit passes on the original **and** fails on a control copy where the flaw is removed, and it asserts a concrete change in balance, owner or state. A test that passes on both proves nothing | M | Removed before v1, since nothing used it. Commit `85565d1` still has it (`exploit.py`) |
| E8b | If imports are missing or the contract cannot be compiled, leave the finding unconfirmed and say why | M | Built, not connected to audits |
| E9 | Audit imported files too | C | Later |
| E10 | Claim checker: take another tool's report and the contract, and say for each function whether the report quotes code that is really inside it. The model that reads the report never sees the contract | M | Built (`claims.py`) |

### 7.2 Command line and API
| ID | Requirement | Pri | Status |
|---|---|---|---|
| C1 | `cassandra audit file.sol` prints findings and coverage; `--json` for machines | M | Built |
| C2 | `--break worker=N` makes an agent fail on purpose | M | Built |
| C3 | Local API: start an audit, poll its status, read the report; localhost only | S | Built |

### 7.3 Web
| ID | Requirement | Pri | Status |
|---|---|---|---|
| W1 | At 1440 × 900 and 390 × 844 the first screen shows one real audit that the visitor can operate | M | Built |
| W2 | Report viewer: source beside findings; a finding highlights its lines | M | Built |
| W3 | Coverage matrix, bug class × function; each cell opens its quote or its reason | M | Built |
| W4 | "Break an agent" switch swaps in a real report where that agent failed | M | Built |
| W5 | Benchmark section reads numbers from `results/`, with sample sizes and limits | M | Built |
| W6 | Run an audit from the page when the local API is on; hide the form when it is off | S | Built |
| W7 | Page for the claim checker | S | [Proposal](proposals/report-and-check-page.md) built |

### 7.4 Evals
| ID | Requirement | Pri | Status |
|---|---|---|---|
| V1 | Recall by class and by location, false alarms on clean contracts, cost, time | M | Built |
| V2 | Slither baseline on the same cases | M | Built |
| V3 | Cassandra on the 20-case dev split | M | Done, 9.4 |
| V4 | Evidence check vs. trusting the agent, on silently damaged code | M | Built |
| V5 | Retrieval: recall@k and MRR for four modes | M | Built |
| V6 | Judge order test: does the verdict flip when the evidence order changes? | S | Done: 3 of 69 changed when reversed, 1 of 69 when asked twice |
| V7 | Full 137-case test split | C | Later (quota) |
| V8 | At least 10 newly written buggy and clean contracts that are in no public benchmark, because models may remember famous ones | M | Done, 8 pairs, 9.4 |
| V8a | Halve the clean contracts flagged without losing recall. Tune on dev only, then test on unseen contracts | M | Built. 12 of 12 found, 1 of 12 clean flagged (5 with notes), 9.4. "Halved" is not proven: the older version never ran on that set |
| V9 | Recall with and without retrieval feeding the agents | C | Later |
| V10 | Exploit writer: confirmed rate on labelled bugs, and false confirmations on clean contracts | M | Postponed |
| V11 | Claim checker on ordinary AI audits, some written from damaged code | M | Done: 61 of 61 seen functions proven when the prompt asks for a quote, 0 of 61 when it does not, 0 of 20 removed ones |
| V12 | Money logic agent: bugs found and clean twins flagged on a sealed set of 10 pairs its author never read, plus a check that the older sets did not get worse | M | Done: 8 of 10 bugs by the rule (7 after reading each hit), 4 of 10 twins flagged; `dev` not worse |
| V13 | Commit raw reports with model name, effort and commit, so tables can be re-scored without model calls. Model output varies between runs; say how many runs were made | M | Built |

## 8. Non-functional requirements

| Area | Target | Today |
|---|---|---|
| Time | Under 3 min to find and judge, under 150 lines; under 6 min with exploits | Mean 77 s on dev, 87 s on new contracts, 4 at once |
| Model input | Under 150k tokens to find and judge; under 300k with exploits | Mean 96k on dev, 90k on new contracts |
| Money | No API bill, but it needs a Codex CLI login and uses that plan's quota. Slither-only runs need no login | Met |
| Reliability | No failure is reported as a clean result | Covered by tests |
| Accessibility | WCAG 2.2 AA contrast; every control works by keyboard; Lenis and movement off under reduced motion | Built; screen readers and real phones not tested |
| Web speed | Largest Contentful Paint under 2.5 s on a mid-range phone; page JS under 250 kB gzipped | JS 172 kB; paint time not measured |
| Platforms | Windows, Linux and macOS | Measured audits on Windows; one full audit each on Linux and macOS with a small local model |

### Security and privacy
- Source reaches the model as fenced, untrusted text. The model has no shell, browser or network tools.
- Slither and the compiler run on a staged copy with a clean environment and time and output limits.
  They can access the network.
- The API binds to `127.0.0.1`, checks the `Host` and `Origin` headers, limits file size (1 MB) and runs one audit at a time, with up to five waiting.
- Contract source is sent to the model provider behind the Codex login. The UI must say so before a run.

## 9. Measured so far

### 9.1 Slither baseline (2026-12-22)
| | dev: 16 buggy contracts with 17 labels, 4 clean | test: 125 buggy, 12 clean |
|---|---|---|
| Recall, right class | 0.588 (95% CI 0.36–0.78) | 0.736 (0.65–0.81) |
| Clean contracts flagged | 2 of 4 | 4 of 12 |

### 9.2 Retrieval (47 AI-written queries, 287 passages)
Hybrid: recall@5 0.681, MRR 0.592, 57 ms. A re-ranker gave recall@5 0.702 and MRR 0.588 at 1,316 ms, so it is off.

### 9.3 Evidence check (3 contracts, one run)
Lost functions still reported as checked: **27 of 44** when trusting the agent, **6 of 44** with verified
quotes. Asking for quotes did most of it (27 → 10); the check in code stopped 4 more. No false alarms
on 26 healthy functions. If one line of a function survives, the check can still be fooled.

### 9.4 Cassandra against Slither (2026-12-23)
**24 contracts that were unseen in the first run (`holdout`)**

| Tool | Bugs found, right class | Clean contracts flagged | Clean flagged, counting minor remarks |
|---|---|---|---|
| Slither | 11 of 12 (95% CI 0.65–0.99) | 4 of 12 (0.14–0.61) | 4 of 12 |
| **Cassandra**, 23 December, five agents | 12 of 12 (0.76–1.00) | 1 of 12 (0.02–0.35) | 5 of 12 |
| **Cassandra**, repeated 2 January, six agents and newest prompt | 12 of 12 (0.76–1.00) | 1 of 12 (0.02–0.35) | 8 of 12 |

One run per contract and version, 24 contracts picked by hash before the first run. **This does not show that Cassandra beats Slither:**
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


## 10. Success metrics for v1

| Metric | Target |
|---|---|
| Recall on dev, right class | At least Slither's 10 of 17. **Met: 12 of 17** |
| Clean contracts flagged | At most 1 of 4 on dev: **met**. At most 3 of 8 on new contracts, as Slither: **missed, 6 of 8** by the older version. The current one flags 1 of 12 on `holdout` (Slither 4), or 5 of 12 with notes |
| Failed runs scored as clean | 0 |
| Findings marked confirmed without a passing exploit | 0 |
| Fresh clone to first report | Under 10 minutes, excluding downloads. Setup took under 1 minute on 23 Dec with a warm package cache |

The dev split has only 17 labels, so the interval will be wide and must be printed next to the number.

## 11. Competition

From our [survey of 115 projects](research/competitors.md).

| | Multi-agent | Runs exploits | Says what was not checked | Verifies quotes behind "no bug here" |
|---|---|---|---|---|
| Plamen | yes | yes | yes, lists unfinished work | records and fuzzes the assumed guard; quote check not found |
| Pashov Solidity Auditor | yes, 12 | not checked | lost agents | not found |
| Hound | two model roles | not checked | share of code visited | not found |
| SwarmProof | yes | yes | not found | not found |
| V12 | not stated | yes | yes, partial-review labels | not found |
| QuillShield | yes | not verified | yes | not found |
| **Cassandra** | yes | runner only so far | yes, per class × function | **yes, and measured** |

"Not found" means not found on public pages, not proven absent. Do not claim "first", "only" or "most
accurate". The defensible line is: *we check the evidence behind "no bug here", and publish how often that helps.*

## 12. Experience and design

Full spec: [DESIGN.md](DESIGN.md).
- Feels like a precise instrument, not a hacker film.
- Learns from Linear (product as the hero, restraint), Dune (one bold colour field, mono labels),
  Lenis and GSAP (scroll with purpose), Motion and React Bits (small, tactile states). Copies none of them.
- Every animation explains something: a claim finding its line, or a check losing its proof.

## 13. Plan to 31 December

| Date | Outcome |
|---|---|
| 23 Dec | PRD, repo, engine hardening, first web version and local API |
| 24 Dec | Cut false alarms (V8a). V3 and V8 were finished a day early |
| 25–26 Dec | Exploit writer postponed. Claim checker, fresh-clone test and judge order test were done on 23 Dec |
| 27 Dec | Web polish with real results |
| 28 Dec | Spare day for fixes |
| 29 Dec | README with final tables |
| 30 Dec | Two-minute demo video |
| 31 Dec | v1.0. Public release only after the owner approves |

**Stretch, only if the musts are done:** QLoRA fine-tuning of a small triage model. Done on
24 December: better than before training, still below always answering "no bug", so it is not used.
**Dropped from v1:** GRPO training and the browser agent from the first brief.
**Cut order if late:** fine-tuning, judge order test, live audits in the page. Never cut: evals, honest gaps.

Who does each task: [TASKS.md](TASKS.md).

## 14. Risks

| Risk | Effect | Response |
|---|---|---|
| Model quota runs out | Accuracy run stalls | `--resume`; failed cases are errors, never clean |
| Accuracy is below Slither | Weaker story | Publish it, show per-class results, combine both |
| Benchmark contracts are famous | Scores look too good | State it; add fresh self-written contracts |
| Hostile contract steers the model | Hidden bug | Fencing, no tools, quote check, Slither runs independently |
| A verified quote is read as "safe" | Misplaced trust | Fixed wording: "checked, quote verified", never "safe" |
| Name clash with Apache Cassandra | Hard to search; import clash | Package is `cassandra_audit`; always write "Cassandra, the smart contract auditor" |
| Dataset licences unclear | Cannot redistribute | Download at setup; keep only labels and hashes |

## 15. Open questions for the owner
1. When should the GitHub repository go public? Licence decided on 23 December: MIT.
2. Free GPU time: Kaggle, decided on 23 December. Done on 24 December.
3. Is the Apache Cassandra overlap acceptable for a public launch?
4. Where should the site be hosted, if at all?
5. Exploit writing: postponed by the owner on 23 December, so v1 ships without it. Later: apply for OpenAI's approved security access, or use another model?
   We do not reword prompts to get around the provider's filter.
