import type { Bundle, Coverage, Evidence, Finding, Report } from './types.ts'

type Obj = Record<string, unknown>
const fail = (what: string): never => {
  throw new Error(`This is not a Cassandra report: ${what}.`)
}
const obj = (v: unknown, at: string): Obj =>
  v !== null && typeof v === 'object' && !Array.isArray(v) ? (v as Obj) : fail(`${at} is not an object`)
const str = (o: Obj, k: string, fallback?: string): string => {
  const v = o[k] ?? fallback
  return typeof v === 'string' ? v : fail(`"${k}" should be text`)
}
const num = (o: Obj, k: string, fallback?: number): number => {
  const v = o[k] ?? fallback
  return typeof v === 'number' && Number.isFinite(v) ? v : fail(`"${k}" should be a number`)
}
const flag = (o: Obj, k: string, fallback?: boolean): boolean => {
  const v = o[k] ?? fallback
  return typeof v === 'boolean' ? v : fail(`"${k}" should be true or false`)
}
const list = <T>(o: Obj, k: string, item: (v: unknown) => T): T[] => {
  const v = o[k] ?? []
  return Array.isArray(v) ? v.map(item) : fail(`"${k}" should be a list`)
}
const text = (v: unknown): string => (typeof v === 'string' ? v : fail('a list holds something that is not text'))
const line = (v: unknown): number => (Number.isInteger(v) ? (v as number) : fail('a line number is not a whole number'))

const finding = (v: unknown): Finding => {
  const o = obj(v, 'a finding')
  return {
    contract: str(o, 'contract'), function: str(o, 'function'), lines: list(o, 'lines', line),
    bug_class: str(o, 'bug_class'), severity: str(o, 'severity'), title: str(o, 'title'),
    explanation: str(o, 'explanation'), source: str(o, 'source'), confidence: num(o, 'confidence'),
    references: list(o, 'references', text), status: str(o, 'status', 'unconfirmed'),
    poc_path: o.poc_path == null ? null : str(o, 'poc_path'),
  }
}
const evidence = (v: unknown): Evidence => {
  const o = obj(v, 'an evidence entry')
  return { function: str(o, 'function'), line: line(o.line), quote: str(o, 'quote'), why: str(o, 'why') }
}
const coverage = (v: unknown): Coverage => {
  const o = obj(v, 'a coverage row')
  return {
    surface: str(o, 'surface'), checked: flag(o, 'checked'), claimed: flag(o, 'claimed', false),
    evidence: list(o, 'evidence', evidence), functions: list(o, 'functions', text), reason: str(o, 'reason', ''),
  }
}
const report = (v: unknown): Report => {
  const o = obj(v, 'the report')
  if (!Array.isArray(o.coverage)) fail('it has no coverage list')
  return {
    target: str(o, 'target'), findings: list(o, 'findings', finding), coverage: list(o, 'coverage', coverage),
    input_tokens: num(o, 'input_tokens', 0), output_tokens: num(o, 'output_tokens', 0),
    seconds: num(o, 'seconds', 0), error: str(o, 'error', ''),
  }
}

/** Accepts `{filename, source, report}` or the bare report that `--json` prints. */
export function toBundle(v: unknown): Bundle {
  const o = obj(v, 'the file')
  if ('report' in o) return { filename: str(o, 'filename'), source: str(o, 'source', ''), report: report(o.report) }
  const r = report(o)
  return { filename: r.target.split(/[\\/]/).pop() || r.target, source: '', report: r }
}

export function parseBundle(json: string): Bundle {
  let v: unknown
  try {
    v = JSON.parse(json)
  } catch {
    throw new Error('This file is not valid JSON.')
  }
  return toBundle(v)
}

export type Sample = 'healthy' | 'broken'
export async function loadSample(name: Sample): Promise<Bundle> {
  const res = await fetch(`/samples/${name}.json`)
  // A static host may answer a missing file with the HTML page and status 200.
  if (!res.ok || res.headers.get('content-type')?.includes('html')) {
    throw new Error(`The sample report /samples/${name}.json is not here yet.`)
  }
  return parseBundle(await res.text())
}
