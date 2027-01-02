import type { Coverage, Evidence, Finding, Report } from './types.ts'

export const BUG_CLASSES: Record<string, string> = {
  reentrancy: 'Reentrancy',
  access_control: 'Access control',
  arithmetic: 'Arithmetic',
  short_addresses: 'Short addresses',
  unchecked_low_level_calls: 'Unchecked calls',
  denial_of_service: 'Denial of service',
  price_oracle: 'Price oracle',
  front_running: 'Front running',
  bad_randomness: 'Bad randomness',
  time_manipulation: 'Time manipulation',
  accounting: 'Money logic',
  other: 'Other',
}
export const className = (surface: string) => BUG_CLASSES[surface] ?? surface

export type CellState = 'checked' | 'unproven' | 'unchecked'
export const STATE_LABEL = { checked: 'Checked, quote verified', reported: 'Report says it was checked', unproven: 'Not proven', unchecked: 'Not checked' } as const
export type Cell = {
  surface: string
  fn: string
  state: CellState
  label: string
  findings: Finding[] // rejected ones are left out
  evidence: Evidence[]
  reason: string
}
export type Matrix = {
  surfaces: string[]
  functions: string[]
  rows: Cell[][]
  gaps: Coverage[] // not tied to a bug class and function pair: slither, judge, imported files
}

export const NEWLINE = /\r\n?|\n/
/** Same rule as split_source_lines() in solidity.py, so line numbers agree. */
export function splitLines(source: string): string[] {
  const lines = source.split(NEWLINE)
  if (!lines.at(-1)) lines.pop()
  return lines
}
export const findingFn = (f: Finding) => (f.contract ? `${f.contract}.${f.function}` : f.function)
export const isRejected = (f: Finding) => f.status === 'rejected'
/** The judge kept it as a remark, not as a bug. */
export const isNote = (f: Finding) => f.status === 'note'

// Same _NON_CODE pattern as solidity.py. Keep strings and line breaks.
const NON_CODE = /\/\/[^\n]*|\/\*.*?(?:\*\/|$)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?/gs
const stripComments = (s: string) => s.replace(NON_CODE, (m) => (m[0] === '"' || m[0] === "'" ? m : ' ' + m.replace(/[^\n]/g, '')))
// Python's word and whitespace classes differ from JavaScript's.
const FILE_TOKEN = /"(?:\\[^\n]|[^"\\\n])*"?|'(?:\\[^\n]|[^'\\\n])*'?|\.{3,}|…|[\p{L}\p{N}_$]+|[^\p{Z}\u0009-\u000d\u001c-\u001f\u0085]/gu
const code = (s: string) => stripComments(s).match(FILE_TOKEN)?.join('\n') ?? ''

/** Like _proof in agents/graph.py, compares tokens after removing comments and requires a word character. */
export function quoteMatches(e: Evidence, lines: string[]): boolean {
  const quote = code(e.quote)
  return /[\p{L}\p{N}_]/u.test(quote) && quote === code(lines[e.line - 1] ?? '')
}

const RANK: Record<CellState, number> = { checked: 0, unproven: 1, unchecked: 2 }

/** `source` may be empty (a bare CLI report). When it is there, every quote is compared again here. */
export function buildMatrix(report: Report, source: string): Matrix {
  const lines = source ? splitLines(source) : null
  const byClass = report.coverage.filter((c) => c.surface in BUG_CLASSES && c.functions.length)
  const gaps = report.coverage.filter((c) => !byClass.includes(c))
  const live = report.findings.filter((f) => !isRejected(f))
  // No agent is asked to check for `other`, so such a finding is only in the list: an empty row would look like missed checks.
  const surfaces = Object.keys(BUG_CLASSES).filter(
    (s) => byClass.some((c) => c.surface === s) || (s !== 'other' && live.some((f) => f.bug_class === s)),
  )
  const seen = [...new Set([...byClass.flatMap((c) => c.functions), ...live.map(findingFn)])]
  // Coverage rows group functions by state, so their order differs per run. File order is stable.
  const firstLine = new Map<string, number>()
  if (lines) {
    const decl = /\b(?:function|modifier)\s+([\w$]+)|^\s*([\w$]+)\s*\(/g
    lines.forEach((l, i) => {
      for (const m of l.matchAll(decl)) {
        const name = m[1] ?? m[2]!
        if (!firstLine.has(name)) firstLine.set(name, i)
      }
    })
  }
  const position = new Map(
    seen.map((fn) => [fn, firstLine.get(fn.slice(fn.lastIndexOf('.') + 1).replace(/[^\w$]/g, '')) ?? Infinity]),
  )
  const functions = seen.sort((a, b) => {
    const [x, y] = [position.get(a)!, position.get(b)!]
    return x === y ? 0 : x - y
  })

  const cell = (surface: string, fn: string): Cell => {
    const base = { surface, fn, findings: live.filter((f) => f.bug_class === surface && findingFn(f) === fn) }
    const rows = byClass.filter((c) => c.surface === surface && c.functions.includes(fn))
    if (!rows.length) return { ...base, state: 'unchecked', label: STATE_LABEL.unchecked, evidence: [], reason: 'The report has no entry for this pair.' }
    const results = rows.map((c) => {
      const evidence = c.evidence.filter((e) => e.function === fn)
      if (!c.checked) return { state: c.claimed ? 'unproven' : 'unchecked', evidence, reason: c.reason } as const
      if (!evidence.length) return { state: 'unproven', evidence, reason: 'Marked as checked, but the report has no quote for it.' } as const
      const bad = lines && evidence.find((e) => !quoteMatches(e, lines))
      if (bad) return { state: 'unproven', evidence, reason: `The quote does not match line ${bad.line} of this source.` } as const
      return { state: 'checked', evidence, reason: '' } as const
    })
    const result = results.reduce((a, b) => (RANK[b.state] > RANK[a.state] ? b : a))
    return { ...base, ...result, label: STATE_LABEL[result.state === 'checked' && !lines ? 'reported' : result.state] }
  }
  return { surfaces, functions, rows: surfaces.map((s) => functions.map((fn) => cell(s, fn))), gaps }
}

/** `setFee` when that is unambiguous, otherwise `Treasury.setFee`. */
export function shortName(fn: string, all: string[]): string {
  const unqualified = (f: string) => f.replace(/^[^(]*\./, '')
  const short = unqualified(fn)
  return all.filter((f) => unqualified(f) === short).length > 1 ? fn : short
}
