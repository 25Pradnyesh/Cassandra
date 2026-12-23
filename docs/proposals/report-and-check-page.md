# Proposal: report page and "Check another audit" page

By Gemini, 2026-12-23, for the owner to decide. **Nothing here is built.** The three decisions are at the end.


## A. Report page

### Wireframes

```text
Desktop (1440 px)
+-------------------------------------------------------------------+
| [SiteNav]  [All agents worked | One agent failed] [Open/drop]     |
| > Audit your own contract (when running: Waiting panel)           |
+-------------------------------------------------------------------+
| Contract.sol   3 findings · 18 of 24 checks have a verified quote |
| [!] Part of this audit failed. (if report.error)                  |
+-------------------------------+-----------------------------------+
| [Code (sticky)]               | What was checked                  |
| 41  function withdraw() {     | [Matrix: bug classes x functions] |
| 42*   msg.sender.call{...}    | [Legend]                          |
|     (marigold = quoted line)  | [Detail: Claim]                   |
|     (vermilion = finding)     |                                   |
|                               | Findings (High, then Medium)      |
|                               | Minor notes (Low / Info)          |
|                               | Other gaps                        |
|                               | Rejected findings                 |
+-------------------------------+-----------------------------------+

Phone (390 px)
+-------------------------------+
| [SiteNav]                     |
| [All | One failed] [Open]     |
+-------------------------------+
| Contract.sol                  |
| 3 findings · 18/24 verified   |
+-------------------------------+
| [Code (sticky 34vh)]          |
+-------------------------------+
| What was checked              |
| [Function picker: withdraw v] |
|  Reentrancy     [L42]         |
|  Access control [!]           |
|  Arithmetic     [gap]         |
| [Detail: Claim]               |
+-------------------------------+
| Findings (High -> Medium)     |
| Minor notes                   |
| Other gaps                    |
| Rejected findings             |
+-------------------------------+
```

### Order, copy, and states
1. **Header & live waiting screen**: `LiveAudit` expands on `--aegean` (`--paper` text). While `job` is active, show a calm waiting panel inside `.live`: heading `"Audit running for {filename}"`, body `"Audits take 1 to 3 minutes. Cassandra reports only when the run finishes; no step-by-step progress is available."`, elapsed counter `"{seconds} s"` (`role="status"`), and disabled submit button `"Audit running"`. No progress bar.
2. **Summary (`.report-head`)**: `"{filename}"`, `"{n} findings"`, `"{proven} of {total} checks have a verified quote"`.
3. **What was checked**: Heading `"What was checked"`. On `<= 700px`, replace horizontal table scrolling with a function selector (`<select>` or prev/next buttons) and a vertical 1-column list of bug classes for that function so nothing scrolls sideways at 390 px.
4. **Findings**: Heading `"Findings"`. Group by `severity`: `"High severity"` then `"Medium severity"` (with count). Empty state: `"No high or medium findings in this report. That does not mean the contract is safe: check what was not verified."`
5. **Minor notes**: Separate section `"Minor notes"` for `low` / `informational` / `note` severities, keeping them apart from bugs. Empty state: `"No minor notes in this report."`
6. **Other gaps** & **Rejected findings**: Unchanged order below Minor notes.

### Interaction & reuse
- **Tap / keyboard**: Desktop `Matrix` keeps arrow-key grid navigation; phone function list uses `Tab` + `Enter`/`Space` on each bug-class row to update `Claim` and scroll `Code`. Finding `"Show line N"` buttons focus `Code` and highlight `.line.finding` (`--vermilion`).
- **Reuse**: `ReportPage`, `Viewer`, `Matrix`, `Legend`, `Claim`, `Code`, `LiveAudit`, `SiteNav`, `Footer`; tokens `--aegean`, `--ink`, `--paper`, `--marigold` (verified line only), `--vermilion` (findings only), `--mist`, `--edge`, `--hatch`, `--sans`, `--mono`.

### Missing data
- `Finding.severity` in `types.ts` is an unconstrained `string`; the UI needs a canonical severity order (`high`, `medium`, `low`, `info`) or backend normalization.
- `LiveAudit` has no cancel endpoint (`DELETE /api/audits/{id}`), so the waiting screen cannot offer `"Cancel audit"`.

---

## B. New page: "Check another audit" (`#/check`)

### Wireframes

```text
Desktop (1440 px)
+-------------------------------------------------------------------+
| [SiteNav]  Report | Check another audit                           |
+-------------------------------------------------------------------+
| Check another audit                                               |
| [Paste or drop .md/.txt report]  [Paste or drop .sol contract]    |
| [Check quotes]   Note: Verified means the tool quoted real code,  |
|                  not that the contract is safe.                   |
+-------------------------------------------------------------------+
| 12 functions: 4 quote verified, 5 claimed without proof,          |
|               3 no claim                                          |
+-------------------------------+-----------------------------------+
| [Code (sticky)]               | Functions                         |
| 18  function swap() {         | [swap]      Quote verified        |
| 19*   require(bal >= amt);    | [mint]      Claimed without proof |
|     (marigold = matched quote)|             - quote not in file   |
|                               | [burn]      No claim (named only) |
|                               | [Claim detail: said + quote]      |
|                               |                                   |
|                               | Claims that do not fit the file   |
+-------------------------------+-----------------------------------+

Phone (390 px)
+-------------------------------+
| [SiteNav]                     |
+-------------------------------+
| Check another audit           |
| [Report textarea / .file]     |
| [Contract textarea / .file]   |
| [Check quotes]                |
+-------------------------------+
| 4 verified · 5 no proof ·     |
| 3 no claim                    |
+-------------------------------+
| [Code (sticky 34vh)]          |
+-------------------------------+
| Functions (tap row -> detail) |
| Claims that do not fit        |
+-------------------------------+
```

### Order, copy, and states
1. **Input band (`.report-top`, `--aegean`)**: Heading `"Check another audit"`, two inputs (`.file` upload + `<textarea>` from `.live`): `"Other tool's report"` and `"Solidity contract"`. Primary button `.button`: `"Check quotes"`.
2. **Empty state (before submit)**: `"Paste another tool's report and the Solidity file to see which claims quote real lines from the contract."`
3. **Error state (`.report-error`)**: Missing input (`"Paste both a report and a Solidity file."`), no functions (`"No functions found in this Solidity file."`), or server failure (`"Could not check this report. Try again."`).
4. **Nothing proven state (`.report-fail` with `--hatch`)**: When `verified == 0` and `claimed > 0`, show: `"No quotes could be verified. This report quotes no matching code. Add this to the other tool's prompt:"` followed by `ASK` in `<code>` with a `"Copy prompt"` button.
5. **Summary (`role="status"`)**: `"{total} functions: {v} quote verified, {u} claimed without proof, {n} no claim"`.
6. **Functions list**: Each row is a button showing function name, state tag, and reason:
   - `VERIFIED`: `.tag` `"Quote verified"` + `bug_classes`
   - `NOT_SPECIFIC` / `ELSEWHERE` / `NOT_IN_FILE` / `NO_QUOTE` / `NO_FUNCTION`: `.tag.tag-gap` `"Claimed without proof"` + exact `Verdict` string
   - `None`: `.tag.tag-gap` `"No claim"` + `"not in the report"` or `"only mentions the name"`
7. **Detail & Claims that do not fit the file**: Selected function shows `said` and verbatim `quotes`. Separate section `"Claims that do not fit the file"` lists `NOT_IN_FILE`, `NO_FUNCTION`, and `ELSEWHERE` rows with `said` and `quotes`.

### Source–quote link, interaction & reuse
- **Tap / keyboard**: `Tab` through function rows; `Enter`/`Space` selects a row, updates the detail box (`aria-live="polite"`), and scrolls `Code` to the matched line in `--marigold` (`.line.verified`).
- **Reuse**: `SiteNav`, `Footer`, `Code`, `.report-top`, `.report-grid`, `.report-source`, `.live` form styles, `.tag`, `.tag-gap`, `.button`, `.file`, `.finding-card`.

### Missing data
- There is no web API route (`POST /api/claims`) exposing `claims.py` to the browser.
- `claims.py` `Row` does not return the matched 1-based line number(s) or `function_spans` line ranges needed to highlight `Code` in `--marigold` without re-searching in JS.
- `Result.functions` does not currently include the `"only mentions the name"` boolean for `None` entries (computed only in `show()`).

---

## Three decisions for the owner
1. **Severity buckets**: Should `"Minor notes"` include only `low` and `info`/`note`, or also `unconfirmed` medium findings?
2. **Phone checked grid**: Confirm replacing the 2D `Matrix` table below `700 px` with a single-function selector + vertical bug-class list to eliminate horizontal scroll.
3. **Claims API & line numbers**: Approve adding `POST /api/claims` plus `matched_lines: list[int]` on `Row` in `claims.py` so the browser can highlight verified quotes in `Code`.
