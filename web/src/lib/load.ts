import type { Bundle, ClaimResult, ClaimRow, ClaimSample, Coverage, Evidence, Finding, Report } from './types.ts'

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

const claimRow = (v: unknown): ClaimRow => {
  const o = obj(v, 'a claim')
  return {
    function: str(o, 'function'), verdict: str(o, 'verdict'), kind: str(o, 'kind'), said: str(o, 'said'),
    bug_classes: list(o, 'bug_classes', text), quotes: list(o, 'quotes', text), matched_lines: list(o, 'matched_lines', line),
  }
}
export function toClaimResult(v: unknown): ClaimResult {
  const o = obj(v, 'the result')
  const functions = Object.entries(obj(o.functions, 'the function list'))
  return {
    functions: Object.fromEntries(functions.map(([name, verdict]) => [name, verdict === null ? null : text(verdict)])),
    rows: list(o, 'rows', claimRow), named: list(o, 'named', text), dropped: num(o, 'dropped', 0),
  }
}

async function sampleText(name: string): Promise<string> {
  const res = await fetch(`/samples/${name}.json`)
  // A static host may answer a missing file with the HTML page and status 200.
  if (!res.ok || res.headers.get('content-type')?.includes('html')) {
    throw new Error(`The sample /samples/${name}.json is not here yet.`)
  }
  return res.text()
}
export type Sample = 'healthy' | 'broken'
export const loadSample = async (name: Sample): Promise<Bundle> => parseBundle(await sampleText(name))
export async function loadClaimSample(): Promise<ClaimSample> {
  const o = obj(JSON.parse(await sampleText('check')), 'the sample')
  return {
    filename: str(o, 'filename'), source: str(o, 'source'), report: str(o, 'report'), notice: str(o, 'notice'),
    result: toClaimResult(o.result),
  }
}

/** The local API. The public site has none, so its forms stay hidden. */
type Answer = {
  live?: unknown; error?: string; id?: string; status?: string; seconds?: number; result?: unknown
  finished_steps?: string[]; total_steps?: number; ahead?: number
}
const read = async (res: Response): Promise<Answer> => (await res.json().catch(() => ({}))) as Answer
export const MAX_UPLOAD = 1_000_000 // same as MAX_BYTES in project.py

/** Who receives an uploaded file, in words, or '' on the public site, which runs no audits. */
export const liveProvider = (): Promise<string> =>
  fetch('/api/config', { signal: AbortSignal.timeout(2000) })
    .then(async (res) => {
      const { live, sent_to: to } = await res.json() as { live?: unknown; sent_to?: unknown }
      if (!res.ok || live !== true || !Array.isArray(to) || !to.length) return ''
      const [first, ...rest] = to.map(String)
      return rest.length ? `${first}, or ${rest.join(' or ')} if that plan reaches its limit` : first!
    })
    .catch(() => '')

/** Starts a job and returns its id, or throws a sentence for the reader. */
export async function startJob(url: string, body: object): Promise<string> {
  const res = await fetch(url, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).catch(() => { throw new Error('Could not reach the local server.') })
  const a = await read(res)
  if (res.ok && a.id) return a.id
  if (res.status === 409) throw new Error('The audit queue is full. Wait for a job to finish, then try again.')
  throw new Error(`Could not start: ${a.error ?? `the server answered ${res.status}`}.`)
}

export async function stopAudit(id: string): Promise<void> {
  const res = await fetch(`/api/audits/${encodeURIComponent(id)}`, { method: 'DELETE' })
    .catch(() => { throw new Error('Could not reach the local server.') })
  if (!res.ok) throw new Error((await read(res)).error ?? 'Could not stop the audit.')
}

/** Asks every two seconds until the job ends. Returns a function that stops asking. */
export function followJob(url: string, on: {
  seconds: (n: number) => void; done: (result: unknown) => void; failed: (why: string) => void
  progress?: (finished: string[], total: number) => void; stopping?: () => void; stopped?: () => void
  waiting?: (message: string) => void
}) {
  let timer = 0
  let stopped = false
  let misses = 0
  const poll = async () => {
    try {
      const res = await fetch(url)
      const a = await read(res)
      if (stopped) return
      if (res.status === 404) return on.failed('It is no longer in memory. Start it again.')
      if (!res.ok) throw new Error(a.error)
      misses = 0
      on.seconds(Math.round(a.seconds ?? 0))
      on.waiting?.(a.status === 'waiting' ? `Waiting, ${a.ahead ?? 0} before this one` : '')
      if (a.finished_steps && a.total_steps) on.progress?.(a.finished_steps, a.total_steps)
      if (a.status === 'stopping') on.stopping?.()
      if (a.status === 'stopped') return on.stopped?.()
      if (a.status === 'error') return on.failed(a.error ?? '')
      if (a.status === 'done') return on.done(a.result)
    } catch {
      if (stopped) return
      if (++misses >= 5) return on.failed('Lost contact with the local server.')
    }
    timer = window.setTimeout(poll, 2000)
  }
  void poll()
  return () => {
    stopped = true
    clearTimeout(timer)
  }
}
