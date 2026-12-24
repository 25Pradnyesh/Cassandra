# Demo video script

By Gemini, 2026-12-23, checked by Claude. Record it after the front end is rebuilt, and re-check every number then.
The saved samples are from 24 December, with all six agents.

| Time | What is on screen | Voice-over |
|---|---|---|
| 0:00–0:15 | Title screen showing the name Cassandra and its tagline, followed by the evidence-check result from the benchmark section: 27 of 44 missing functions reported as checked when trusting agents. | AI auditors review smart contracts—programs that hold money—for bugs. The catch is "no bugs found." You can't tell if the model read the code or skipped it. When we silently removed function bodies, agents still claimed twenty-seven of forty-four missing functions were checked. |
| 0:15–0:40 | The pipeline diagram (Slither over MCP, Planner, six agents in parallel, quote check in plain code, Judge, similar past bugs, Report), then the saved report view for `examples/Treasury.sol` showing the source code, the findings list, and the coverage grid. Selecting a checked cell opens its verified quote joined to the matching line in `Treasury.sol`, and selects the `setFee` finding showing that anyone can call it. | Cassandra is an open-source AI auditor for Solidity. Six specialist agents scan in parallel, and a judge tries to refute them. To mark a function checked, an agent must quote a line from inside it, verified by plain code. On this practice contract, opening a checked cell joins the quote to its source line, and flags that anyone can call `setFee`. |
| 0:40–1:00 | Terminal running `uv run python -m cassandra_audit.agents examples/Treasury.sol --break access_control=9` (or the "Break an agent" switch in the report view), switching to the broken-agent report for `examples/Treasury.sol` showing the `setFee` finding absent and the coverage grid stating `access control NOT CHECKED: agent failed after retries`. | What if an agent fails? We break the access-control agent on purpose. It misses `setFee`. Instead of hiding the failure, the report admits it: access control not checked, agent failed after retries. |
| 1:00–1:25 | Terminal running `uv run python -m cassandra_audit.claims` on Pashov's twelve-agent auditor report (`results/pashov-auditor/report.md`) against `examples/Treasury.sol`, showing verified quotes for `withdraw`, `draw`, and `enter`, missing quotes for `draw` weak randomness and the `setFee` lead, and no mention of `deposit`, `setOwner`, or the constructor alongside the report's scope table. | The claim checker tests other tools' reports. A model lists claims without seeing the contract, and plain code checks quotes against the file. On a twelve-agent auditor's report for this contract, three findings quote real code, two show none, and three functions go unmentioned despite a full-file scope table. |
| 1:25–1:48 | Benchmark section showing the quote-check table (27 of 44 vs. 6 of 44) and the unseen `holdout` comparison table (24 contracts: Cassandra 12 of 12 bugs, 1 of 12 clean flagged, 5 of 12 counting minor remarks; Slither 11 of 12 bugs, 4 of 12 clean flagged, and 0 of 12 with low-severity alerts hidden), with the 95% confidence intervals and limits visible. | Verified quotes cut false checks on damaged code from twenty-seven of forty-four to six of forty-four, though a single surviving line can still fool it. On twenty-four unseen contracts, Cassandra found twelve of twelve bugs and flagged one clean one, or five with minor notes. Slither found eleven of twelve and flagged four, or zero hiding low-severity alerts, with overlapping intervals. |
| 1:48–2:00 | Summary screen showing Cassandra's current limits (unread imports listed as not checked, no exploit confirmation yet) and the repository link. | Cassandra doesn't replace human audits, read imports, confirm bugs with exploits yet, or certify a contract bug-free. It shows what it found, checked, and missed. |

## Shot List

1. **Title and problem stat**: Capture the Cassandra heading/tagline and the benchmark result showing `27 of 44` damaged functions reported as checked when trusting agents.
2. **Pipeline diagram**: Capture the Mermaid/architecture flow showing `Slither over MCP` → `Planner` → `6 agents in parallel` → `Quote check in plain code` → `Judge` → `Similar past bugs` → `Report`.
3. **Real audit and quote-to-line link**: Open the saved report for `examples/Treasury.sol` (`web/public/samples/`) showing the contract source, findings list, and coverage grid. Record clicking a verified cell to reveal its quoted line matched to the line in `Treasury.sol`, and selecting the `setFee` finding.
4. **Breaking an agent on purpose**: Record running `uv run python -m cassandra_audit.agents examples/Treasury.sol --break access_control=9` in the terminal (or toggling the "Break an agent" switch in the report viewer), then show the resulting report where `setFee` is missed and the coverage grid displays `access control NOT CHECKED: agent failed after retries`.
5. **Claim checker on Pashov's report**: Record running `uv run python -m cassandra_audit.claims` on `results/pashov-auditor/report.md` and `examples/Treasury.sol`, showing verified code quotes for `withdraw`, `draw`, and `enter`, unquoted findings for `draw` (weak randomness) and `setFee`, and the scope table vs. unmentioned `deposit`, `setOwner`, and constructor.
6. **Measured results and limits**: Capture the benchmark tables for the quote-check test (`27 of 44` vs. `6 of 44`) and the `holdout` run (`24` contracts, `12 of 12` vs. `11 of 12`, `1 of 12` / `5 of 12` vs. `4 of 12` / `0 of 12`, plus the 95% confidence intervals and printed limits).
7. **Closing**: Capture the "Not there yet" / limits list (unread imports, no exploit confirmation yet, does not replace a human audit) and the repository view.

## Numbers Used and Sources

| Number | Meaning in script | Source file |
|---|---|---|
| `27 of 44` | Missing/damaged functions still reported as checked when trusting agents | `README.md` ("Measured results"), `docs/PRD.md` (section 9.3), `src/cassandra_audit/evals/README.md` ("Proof of checking") |
| `6 of 44` | Missing/damaged functions still reported as checked with verified quotes | `README.md` ("Measured results"), `docs/PRD.md` (section 9.3), `src/cassandra_audit/evals/README.md` ("Proof of checking") |
| `6` | Specialist bug-class agents running in parallel | `README.md` ("Summary", "How it works"), `docs/PRD.md` (sections 1, 6) |
| `9` | Failure flag value in `--break access_control=9` | `README.md` ("Run it") |
| `12` (agents) | Agents in Pashov's open-source Solidity auditor | `README.md` ("Check another tool's audit"), `docs/PRD.md` (section 11), `src/cassandra_audit/evals/README.md` ("Pashov's auditor") |
| `3` (findings with real code) | Pashov report findings on `withdraw`, `draw`, and `enter` with real code | `README.md` ("Check another tool's audit") |
| `2` (findings with no code) | Pashov report findings on `draw` weak randomness and `setFee` lead without code | `README.md` ("Check another tool's audit") |
| `3` (unmentioned functions) | `deposit`, `setOwner`, and the constructor omitted from Pashov's report | `README.md` ("Check another tool's audit") |
| `1` (surviving line) | One surviving line of a function can still fool the quote check | `README.md` ("Not there yet"), `docs/PRD.md` (section 9.3) |
| `24` | Unseen `holdout` contracts (12 buggy, 12 clean) | `README.md` ("Measured results"), `docs/PRD.md` (section 9.4), `src/cassandra_audit/evals/README.md` ("Cassandra against Slither") |
| `12 of 12` | Cassandra bugs found (right class) on `holdout` | `README.md` ("Measured results"), `docs/PRD.md` (section 9.4), `src/cassandra_audit/evals/README.md` ("Cassandra against Slither") |
| `1 of 12` | Cassandra clean contracts flagged on `holdout` (excluding minor notes) | `README.md` ("Measured results"), `docs/PRD.md` (section 9.4), `src/cassandra_audit/evals/README.md` ("Cassandra against Slither") |
| `5 of 12` | Cassandra clean contracts flagged on `holdout` when counting minor notes | `README.md` ("Measured results"), `docs/PRD.md` (section 9.4), `src/cassandra_audit/evals/README.md` ("Cassandra against Slither") |
| `11 of 12` | Slither bugs found (right class) on `holdout` | `README.md` ("Measured results"), `docs/PRD.md` (section 9.4), `src/cassandra_audit/evals/README.md` ("Cassandra against Slither") |
| `4 of 12` | Slither clean contracts flagged on `holdout` | `README.md` ("Measured results"), `docs/PRD.md` (section 9.4), `src/cassandra_audit/evals/README.md` ("Cassandra against Slither") |
| `0 of 12` | Slither clean contracts flagged on `holdout` when low-severity alerts are hidden | `README.md` ("Measured results"), `docs/PRD.md` (section 9.4), `src/cassandra_audit/evals/README.md` ("Cassandra against Slither") |
