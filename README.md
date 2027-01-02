# Cassandra

**AI audits you can check.** An open-source AI auditor for Solidity smart contracts, on your computer or on your pull requests.

[Website](https://cassandra-audit.vercel.app) · [Sample report](https://cassandra-audit.vercel.app/#/report) · [Run it](#run-it) · [GitHub Action](docs/github-action.md) · [Marketplace](https://github.com/marketplace/actions/cassandra-smart-contract-audit) · [Results](#measured-results) · [Limits](#not-there-yet)

[![Tests](https://github.com/25Pradnyesh/Cassandra/actions/workflows/test.yml/badge.svg)](https://github.com/25Pradnyesh/Cassandra/actions/workflows/test.yml)

![Home page: the headline "AI audits you can check line by line" inside a scene of blue engravings](docs/images/home-desktop.jpg)

Six specialist agents look for bugs in parallel, a judge tries to refute them, and the report states
what was found, what was checked, and what was **not** checked.

An agent cannot just say "I checked this function". It must quote a real line from inside it, and
ordinary code compares that quote with the file.

![Recording of the website: picking a cell draws a line from the agent's quote to that line in the contract. When the access control agent is broken on purpose, its whole row turns to "not checked".](docs/images/proof-demo.gif)

*Recorded on the website, with two saved audits of a practice contract. In the second one, the access control agent was made to fail.
[Try it yourself](https://cassandra-audit.vercel.app/#demo), no login needed.*

It helps a human reviewer. It does not replace an audit, and "checked" never means "safe".
Not related to the Apache Cassandra database.

> In the myth, Cassandra told the truth and nobody believed her. This one shows its evidence.

## Example

`examples/Treasury.sol` is vulnerable on purpose. These are two real runs from
2 January 2027, saved in `web/public/samples/`:

| | All agents working | Access-control agent broken on purpose |
|---|---|---|
| Finds `withdraw` reentrancy | yes | yes |
| Finds that anyone can call `setFee` | yes | **no** |
| Finds that ticket money above the prize is stuck for good | yes | yes |
| Calls the predictable lottery draw a bug | yes | yes |
| Report says | access control checked | **access control NOT CHECKED: agent failed after retries** |

The two runs are separate, and a model does not repeat itself exactly, so wording and smaller notes differ.

![Report page: the code next to a grid of what was checked](docs/images/report-desktop.jpg)

## How it works

![The steps: contract, Slither, planner, six agents at the same time, quote check in plain code, judge, report. One agent's quote fails the check, and the report lists that claim as not proven.](docs/images/how-it-works.svg)

| Folder | What it does |
|---|---|
| `src/cassandra_audit/agents` | LangGraph pipeline, retries, failure routes, quote check |
| `src/cassandra_audit/mcp_server` | Slither MCP tool that works on a copy without shell access and can access the network ([details](src/cassandra_audit/mcp_server/README.md)) |
| `src/cassandra_audit/rag` | Hybrid search over past audit findings ([details](src/cassandra_audit/rag/README.md)) |
| `src/cassandra_audit/evals` | Benchmark, baseline and scoring ([details](src/cassandra_audit/evals/README.md)) |
| `src/cassandra_audit/server.py`, `web/` | Local API and web page |

## Run it

You need git, [uv](https://docs.astral.sh/uv/getting-started/installation/) and, for the default model, the
[Codex CLI](https://github.com/openai/codex). Sign in to Codex first (`codex login`), because setup checks it at the end.
To use another model or an API, set its variables from further down before you run setup.
The measured audits ran on Windows 11. On Ubuntu and macOS one full audit each ran on GitHub with a small local model ([run](https://github.com/25Pradnyesh/Cassandra/actions/runs/53266245505), 2 January): it shows that the program works there, not that such a model audits well.
On a fresh Ubuntu:

```
sudo apt install git curl
curl -LsSf https://astral.sh/uv/install.sh | sh
curl -fsSL https://chatgpt.com/codex/install.sh | sh
codex login                                 # in a new terminal, so that it finds uv and codex
```

Then:

```
git clone https://github.com/25Pradnyesh/Cassandra
cd Cassandra
uv run cassandra setup
uv run cassandra audit examples/Treasury.sol
```

To audit a whole project, give its folder: `uv run cassandra audit path/to/project` lists the contract files and the rough cost, and `--yes` starts the audits, one file after another.
After that, one to four more calls look at the linked contracts together, for bugs that need two of them (not in version 1.1.0). Every place they name is compared with the files, and a judge reviews what they report. If every model reaches its usage limit, the run stops, keeps the finished reports and names the files it did not audit.

`uv run cassandra serve` opens the local web page at http://127.0.0.1:8765 until you press Ctrl+C. Setup needs Node to build that page, see below.
`uv run cassandra doctor` checks what's missing without calling a model.

uv's default dependency groups install the audit and web dependencies. Setup downloads Solidity 0.8.28 and a small
search model, indexes past bugs, and builds the web page if Node 22.12 or newer is installed. The first run can take a few
minutes. Run setup again after an update, or to finish missing steps.
A contract that needs another compiler gets it from the official Solidity site during the audit.

Audits use the quota of your plan: about 35,000 input tokens for a small contract with Codex (mean of 26 contracts, 2 January). Version 1.1.0 uses about 90,000. Contract source is sent to the model
provider.

`--sarif report.sarif` also writes the findings in SARIF, the format GitHub code scanning reads. Run it from the root of your
repository, so that the file paths match. The parts that were not checked are in the file as notifications, not as findings, so look there too.

**On pull requests.** The GitHub Action audits one contract with your own API key. After version 1.1.0 it also takes a folder, and then audits only what the pull request changed. Its summary shows the findings by severity
and what was not checked:

```yaml
- uses: 25Pradnyesh/Cassandra@v1.1.0
  id: audit
  with:
    contract: contracts/Treasury.sol
    api-url: ${{ vars.CASSANDRA_API_URL }}      # an OpenAI-style API
    api-key: ${{ secrets.CASSANDRA_API_KEY }}
    model: ${{ vars.CASSANDRA_MODEL }}
    fail-on: high                               # optional: fail the job on a high finding
```

The output `sarif` is the path of the report. If the contract imports libraries, install them in an earlier
step. The action ran on a real pull request with a stand-in for the API, and outside a pull request with a real local model. No paid API was tried yet. The
[guide](docs/github-action.md) has the whole workflow and the costs.

`CASSANDRA_MODEL` picks the model. With several, separated by commas, the next one takes over when a plan reaches its limit:

```
export CASSANDRA_MODEL=gemini-4-hydrogen-medium,gpt-6.2-sol,claude-sonnet-5-6
export CASSANDRA_TIMEOUT=600
```

That is for Linux and macOS. In PowerShell: `$env:CASSANDRA_MODEL = "gemini-4-hydrogen-medium,gpt-6.2-sol"`.
Every model you name needs its tool installed and signed in.

| Model name starts with | Runs through, signed in | Good to know |
|---|---|---|
| `gpt` | Codex CLI | the default. The planted-bug tests below used it, and the 7 longest real contracts |
| `gemini` | Antigravity CLI (`agy`) | audited the 21 shorter real contracts. Its web search cannot be switched off, so avoid it for contracts you do not trust |
| `claude` | Claude Code | tried on two contracts, not measured |

A contract is sent to every provider that takes part, and a switch mixes models inside one report.

To use an OpenAI-compatible API for every model in `CASSANDRA_MODEL`, set `CASSANDRA_API_URL`.
On Linux or macOS, run these before starting Cassandra:

```sh
export CASSANDRA_API_URL=https://api.openai.com/v1
export CASSANDRA_API_KEY='your-key'
export CASSANDRA_MODEL='your-model'
```

In PowerShell, run `$env:CASSANDRA_API_URL = "https://api.openai.com/v1"; $env:CASSANDRA_API_KEY = "your-key"; $env:CASSANDRA_MODEL = "your-model"`.
Leave the key unset for a local service that needs none, such as `http://localhost:11434/v1`.
HTTPS uses the system proxy settings. Plain HTTP goes directly to `localhost`, `127.0.0.1` or `::1`.
The endpoint must support JSON-schema responses. If you set `CASSANDRA_EFFORT`, the endpoint must also support `reasoning_effort`.
Temporary limits and service outages can trigger up to four retries within the model call's `CASSANDRA_TIMEOUT`.
The doctor checks the URL locally. To check your key and model, run a small audit.
Cassandra sends contracts to that service. API providers bill per token, and a small contract took up to 90,000 input tokens in version 1.1.0. Most of that came from the Codex program, so an API should need less, but that was not measured.
This mode was tried with real models on a local Ollama server, on Linux and macOS. No paid API service has been tried yet.

**Contracts with imports.** Give the path of the contract inside its project. Imports are followed through `foundry.toml`,
`remappings.txt`, `lib/` and `node_modules/`, so install the project's libraries first
(`forge install`, or `npm install --ignore-scripts`: without that option a project you do not trust can run its own code on your computer).
Slither compiles all of it. The agents read the imported code as background, the project's own files first, up to about
40,000 characters. If they are longer, the bodies of functions that the contract does not use are left out first (not in version 1.1.0). Each report lists what was read, shortened, left out or not found.
Linked imports, including pnpm packages, are followed when they resolve to Solidity files inside the project.

The local web page shows saved reports and can start live audits, one at a time with up to five waiting (the queue is not in version 1.1.0). It keeps the latest 20 audit reports and their contract
source in `data/cache/reports/`.

Tests: `uv run pytest`. They make no model calls. Some are skipped until you run `uv run solc-select install 0.4.25`
and `uv run python scripts/fetch_benchmark.py`.

## Measured results

Cassandra's scores were measured before the engine fixes of 24 December 2026. Only the 26 December column of the last table is newer.
Since 31 December agents must also quote the state variables and inheritance. Since 1 January 2027 they must also quote every state write and external call (not in version 1.1.0). Both changed their prompt. Only the `holdout2` table and the repeat of `holdout` below are bug-finding scores made with the new prompt.

| Test | Result |
|---|---|
| Damaged code still reported as "checked" | 27 of 44 functions when trusting agents, **6 of 44** with one quote per function (3 contracts, 1 run) |
| The same damage, when every state write and external call that Slither lists must be quoted too (after version 1.1.0) | **0 of 44**, but the rule was designed on these contracts. On 3 others: **1 of 25**, against 5 of 25 with one quote |
| The rule of 2 January, which also asks for guards and every state variable (10 unseen contracts, 1 run) | **5 of 60** damaged functions still passed, the same 5 as without guards, and 21 of 60 with one quote. Removed state variables: **0 of 15** contracts passed, before 15 of 15. It wrongly doubted 6 of 95 undamaged functions, 3 with one quote |
| Undamaged functions wrongly doubted by the rule of 1 January | 1 of 168 in 6 longer contracts, against 0 with one quote |
| Slither baseline, 125 buggy + 12 clean contracts | finds 0.736 of labelled bugs (95% CI 0.65–0.81), flags 4 of 12 clean ones |
| Same findings listed in reverse order | the judge changed its mind on 3 of 69, against 1 of 69 when simply asked twice. Since 2 January it always gets them in the same order |
| Search over past bugs, 47 queries | recall@5 0.681, MRR 0.592, 57 ms |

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

**36 more unseen contracts (`holdout2`), with six agents and the prompt of 2 January**

| Tool | Bugs found, right class |
|---|---|
| Slither, all alerts | 30 of 36 (95% CI 0.68–0.92) |
| **Cassandra** | 27 of 36 (0.59–0.86) |
| Slither, low-severity alerts hidden | 26 of 36 (0.56–0.84) |

One run per contract, no clean ones in this set. **No advantage over Slither here either**, and the intervals overlap.
- Of the 9 bugs Cassandra missed, 3 were reported in the right place under another class, 5 were dismissed or filed as notes because the contract as
  written can never receive or hold the money, and 1 was filed as a note for another reason. Slither reported all 9. One Slither crash counts as a miss.
- Cassandra found 6 bugs that Slither missed.
- The contracts are public, so the model may remember them.

An older version found 12 of 17 and 8 of 8 bugs on two sets that were later used for tuning. Those tables, and the
drawbacks of each set, are in the [evals README](src/cassandra_audit/evals/README.md).

The scores above were made before the sixth agent, for money logic bugs, was added on 23 December.

**Money logic bugs, with six agents (`logic`, sealed until the run)**

| Tool | Bugs found, right class and place | Same, after reading each hit | Clean twins flagged |
|---|---|---|---|
| Slither | 1 of 10 (95% CI 0.02–0.40) | 0 of 10 | 7 of 10 (0.40–0.89) |
| **Cassandra** | 8 of 10 (0.49–0.94) | 7 of 10 (0.40–0.89) | 4 of 10 (0.17–0.69) |

One run, 10 contracts with a planted bug and 10 clean twins, all written by an AI model, so easier than real code.
- One hit of each tool is another problem that sits on the planted lines. The third column leaves those out.
- Cassandra described the other three planted bugs too, but filed them as notes, which do not count.
- It is still noisy: with notes and Slither's alerts counted, 8 of the 10 clean twins got a remark.
- Slither is not built for this kind of bug. This says little about the two tools in general.

**Real audited contracts, before and after the official fix**

28 files from 16 public audits (EVMbench), with 35 high-severity bugs that human auditors confirmed. One run each.

| Confirmed bugs reported | With imports, 26 December | Each file alone, 24 December |
|---|---|---|
| Before the fix | **28 of 35** (95% CI 0.64–0.90) | 22 of 35 (0.46–0.77), a failed audit counts as a miss |
| After the fix | **2 of 35** (0.02–0.19). In both the code still has the flaw, see below | 0 of 32 (0.00–0.11), two failed audits left out |
| Model | Gemini for the 21 shorter files, Codex for the 7 longest | Gemini |

- **The gain is not proven to come from imports.** The intervals overlap, the model changed for the longest files, and the
  code changed in other ways too. On the 21 files that Gemini audited both times: 20 of 24 now, 18 of 24 before.
- The two bugs reported after the fix: in one, the fix adds an owner check that is itself broken in an imported file; in the
  other, the fix does nothing while a fee is set to zero.
- It stays noisy: the 28 fixed contracts got 125 other findings, about 2 each from Gemini and 9 each from Codex. No person has
  checked these. On 2 January two AI models read them against the code. Codex read all 125: 63 real, 45 minor, 3 wrong, 14 cannot tell.
  Gemini read them too: 79 real, 26 minor, 3 wrong, 17 cannot tell. Both called the same 57 real. Take that as an upper limit: on 20 findings that Claude had read before, both
  models found all 6 real ones, but neither recognised any of the 3 wrong ones.
- In the first run the fixed files gave hints in comments, so its "0 of 32" is weak evidence. The second run had them removed.
- In the first run, fixed files got 78 other findings, about 3 each. Claude read a random 20 against the code: **6 real** (30%, 95% CI
  0.15–0.52), 9 minor, 3 wrong, 2 that cannot be decided from the code we had. No second person checked this.
- In 9 of the 10 bugs that finished audits of the first run missed, the agents had proven that they read the function. So "checked" does not
  mean a bug there would have been seen. [Causes](src/cassandra_audit/evals/README.md#why-10-bugs-were-missed).
- The audits are public, so the model may remember them.

**Linked contracts reviewed together (the extra step of a folder audit)**

17 of these projects, where the audited file is linked to another file, with 18 confirmed bugs. One run, 9 before-fix projects with Gemini and 8 with Codex.

| | Confirmed bugs reported |
|---|---|
| Before the fix | 7 of 18 (95% CI 0.20–0.61) |
| After the fix | 0 of 18 (0.00–0.18) |

Two of the 7 had been missed by the audits file by file, which found 13 of the 18. So the step adds to them and does not replace them.
It also reported 43 other findings on the 17 fixed projects, which nobody has checked.

Raw outputs are in `results/` and `data/rag/`. Limits are explained next to each table in the linked READMEs.

## Check another tool's audit

Give it any AI tool's report, as text, and the contract. For each function it says whether the report quotes code that
is really inside that function:

```
uv run cassandra check audit.md contract.sol

  Treasury.setFee    VERIFIED    access_control
  Treasury.enter     NOT PROVEN  no usable quote
  Treasury.draw      NO CLAIM    the name is in the report, but no claim was found
```

A model reads the report and lists its claims, without ever seeing the contract. Plain code does the comparing.
We tried it on 18 reports that a single prompt to `gpt-6.2-sol` wrote about 3 contracts, 12 of them from damaged copies:

| | Functions the tool could see | Functions whose code was removed first |
|---|---|---|
| Ordinary audit prompt | 0 of 61 proven | 0 of 20 |
| Same prompt plus one sentence asking for a quoted line | **61 of 61 proven** | **0 of 20** |

So an ordinary AI audit gives you nothing to check, and one sentence fixes that. The checker prints that sentence when it
is needed. The agent described the damaged functions as empty or broken and did not bluff, so this does not show that
the checker catches lies. One file at a time.

**On a real tool.** We ran [Pashov's open-source auditor](https://github.com/pashov/skills) (12 agents) on
`examples/Treasury.sol` and checked its [report](results/pashov-auditor/report.md):

- Its findings on `withdraw`, `draw` and `enter` come with code that is really there: reentrancy, ticket money that gets
  stuck, and a player list that can grow too long.
- Its weak-randomness finding on `draw` and its `setFee` lead look right to us, but show no code. Six of the 12 agents
  did quote the randomness line; the merged report lost it.
- It says nothing about `deposit`, `setOwner` or the constructor, while its scope table lists the whole file as reviewed.

This is one run on one small practice contract, so it does not rate that tool. We ran its steps by hand; the
[details](src/cassandra_audit/evals/README.md#pashovs-auditor) say how.

## How it differs

Many AI auditors exist, and we do not claim to find more bugs than they do. We looked at [115 projects](docs/research/competitors.md).
What we concentrate on is the claim "no bug here":

| | What the report shows about coverage |
|---|---|
| [Hound](https://github.com/scabench-org/hound) | which parts of the code the agent loaded, as a percentage |
| [Pashov Solidity Auditor](https://github.com/pashov/skills) | how many agents were lost during the run |
| [Plamen](https://github.com/PlamenTSV/plamen) | unfinished work, and the guard behind a "safe" verdict |
| **Cassandra** | every function x bug class: a quote that code compared with the file, or "not checked". Can also check other tools' reports |

We also publish how often that check fails (see the damaged code rows above). From public pages and code. Of the other three we only ran Pashov's, once, on one practice contract.

## Not there yet
- An audit of a single file can miss a bug that needs two contracts together. Only a folder audit looks for those, in up to four extra calls of at most 150,000 characters each. It names the pairs that did not fit.
- A quote shows that the agent had the line, not that its reasoning is right.
- It does not replace a human audit, and there is no hosted version: you run it yourself.
- No measured advantage over Slither with its low-severity alerts hidden, on either of the two unseen sets.
- No finding is confirmed by an exploit yet, and version 1 ships without that. In a
  first trial of 8 attempts none was confirmed and the model provider's safety filter refused 4.
- Since 2 January the quote check also asks for every state variable and, in functions without state writes, calls or returns, for every `require` and `if`. It can still be fooled: 5 of 60 damaged functions passed, see above. If Slither cannot list those lines, a simpler reading of the source does, and the report says so. On 20 contracts it asked for 154 of the 157 lines on Slither's list, and for 82 more statements. The other 3 were function headers.

Found a security problem in Cassandra? See [SECURITY.md](SECURITY.md). Want to help? See [CONTRIBUTING.md](CONTRIBUTING.md).
Plan and requirements: [docs/PRD.md](docs/PRD.md). Similar projects: [survey](docs/research/competitors.md).

## Licence

[MIT](LICENSE), for the code and the files written for this project. Setup downloads audit texts, and the benchmark
fetch script downloads benchmark contracts. Both keep their own licences. The saved scores give line numbers instead of their code; a few reports quote single lines.
`results/pashov-auditor` was made with [pashov/skills](https://github.com/pashov/skills), see the notice there. The engravings on the website were made with Google Gemini.

Built by [Pradnyesh](https://github.com/25Pradnyesh).
