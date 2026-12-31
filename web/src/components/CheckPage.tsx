import { type FormEvent, Fragment, type ReactNode, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { followJob, liveProvider, loadClaimSample, MAX_UPLOAD, startJob, toClaimResult } from '../lib/load.ts'
import { className, shortName, splitLines } from '../lib/matrix.ts'
import { useLineInView, useMedia } from '../lib/media.ts'
import type { ClaimResult, ClaimRow, ClaimSample } from '../lib/types.ts'
import { Code } from './Code.tsx'
import { Footer } from './Footer.tsx'
import { SiteNav } from './Nav.tsx'

// Same words as ASK and Verdict in claims.py
const ASK = 'For every function you reviewed, show one complete line of code from inside its body that supports your verdict.'
const VERIFIED = 'quote verified'
const ELSEWHERE = 'quote is in the file, but not inside this function'
const MISFITS = ['quote is not in the file', 'this name is not in the file']

type Shown = { filename: string; source: string; result: ClaimResult }
const flat = (s: string) => s.replace(/\*\*|`/g, '').replace(/\s+/g, ' ').trim()
const classes = (names: Iterable<string>) => [...names].map((c) => className(c).toLowerCase()).join(', ')

function Copy({ text, label }: { text: string; label: string }) {
  const [said, setSaid] = useState('')
  const copy = () =>
    navigator.clipboard.writeText(text).then(() => setSaid('Copied'), () => setSaid('Copy failed')).then(() => setTimeout(() => setSaid(''), 2000))
  return (
    <div className="copy">
      <code>{text}</code>
      <button type="button" className="link" onClick={copy} aria-label={label}><span aria-live="polite">{said || 'Copy'}</span></button>
    </div>
  )
}

export function CheckPage() {
  const [live, setLive] = useState<string | null>(null)
  const [sample, setSample] = useState<ClaimSample | null>(null)
  const [error, setError] = useState('')
  const [own, setOwn] = useState<Shown | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)

  useEffect(() => {
    void liveProvider().then(setLive)
    loadClaimSample().then(setSample, (e: Error) => setError(e.message))
  }, [])
  useEffect(() => {
    if (!own) return
    heading.current?.scrollIntoView()
    heading.current?.focus({ preventScroll: true })
  }, [own])

  return (
    <>
      <header className="page-top">
        <div className="page-card">
          <SiteNav />
          <div className="page-head check-head">
            <img className="page-art" src="/art/check.avif" alt="" loading="lazy" />
            <h1>Check another audit</h1>
            <p className="lead">
              An AI auditor can say a function is fine without having read it. This compares another tool's report with the contract and
              shows which claims quote a line that is really there.
            </p>
            {live && <Form onResult={setOwn} sentTo={live} />}
          </div>
        </div>
      </header>
      {/* Nothing below may move once it is shown, so wait for the example. */}
      {live === null || !(own || sample || error) ? <main className="report-empty" /> : <main>
        {live === '' && (
          <section className="wrap check-steps" aria-labelledby="steps-title">
            <h2 id="steps-title">What it does</h2>
            <ol>
              <li>A model reads the other tool's report and lists what it claims. It never sees the contract, so it cannot repair a bad quote.</li>
              <li>Ordinary code, not a model, looks for each quoted line inside the function the report names.</li>
              <li>You get one row for each function: quote verified, claimed without proof, or no claim.</li>
            </ol>
          </section>
        )}
        {own ? (
          <section aria-labelledby="result-title">
            <div className="wrap check-intro"><h2 id="result-title" ref={heading} tabIndex={-1}>Result</h2></div>
            <Result shown={own} />
          </section>
        ) : (
          <section aria-labelledby="result-title">
            <div className="wrap check-intro">
              <h2 id="result-title">A real example</h2>
              <p className="lead">
                We ran <a href="https://github.com/pashov/skills">Pashov's open-source auditor</a> once on our practice contract and checked its
                report. One run on one small contract does not rate that tool.
              </p>
              {error && <p role="alert">{error}</p>}
              {sample && <Source sample={sample} />}
            </div>
            {sample && <Result shown={sample} />}
          </section>
        )}
        <section className="check-run" aria-labelledby="run-title">
          <div className="wrap">
            <div>
              <h2 id="run-title">{live ? 'Get a report that can be checked' : 'Check your own files'}</h2>
              {live === '' && (
                <p>This public page only shows an example. To check your own files, run it on your computer. You need Python 3.12 or 3.13, uv, Node, and the Codex CLI with a login. Codex reads the report. Get the <a href="https://github.com/25Pradnyesh/Cassandra">code from GitHub</a>. These commands run inside its folder.</p>
              )}
            </div>
            <div>
              {live === '' && (
                <>
                  <h3>With this page</h3>
                  <Copy label="Copy the commands for this page" text={'uv run cassandra setup\nuv run cassandra serve'} />
                  <p>Then open <code>http://127.0.0.1:8765/#/check</code></p>
                  <h3>Or in a terminal</h3>
                  <Copy label="Copy the terminal command" text="uv run cassandra check report.md contract.sol" />
                  <h3>Ask the other tool for quotes</h3>
                </>
              )}
              <p>Many reports quote no code, so there is nothing to check. Add this to the other tool's prompt:</p>
              <Copy label="Copy the prompt" text={ASK} />
              <p>
                We tried this with one model on 3 contracts. An ordinary prompt gave a verified quote for 0 of 61 functions. With this sentence
                added, it was 61 of 61. Functions whose code we had removed are not counted here.
              </p>
            </div>
          </div>
        </section>
      </main>}
      <Footer />
    </>
  )
}

function Source({ sample }: { sample: ClaimSample }) {
  return (
    <details className="check-source">
      <summary>Read the report, how it was made, and its licence</summary>
      <p>
        We ran the tool's steps by hand on <code>{sample.filename}</code>, without the comment that says the file is vulnerable. Codex
        refused its instructions, so its 12 agents ran on Claude Sonnet 5.6, and a 13th merged their answers into this report. A model
        listed the claims once. Code compared the quotes.
      </p>
      <pre tabIndex={0} role="region" aria-label="The report">{sample.report}</pre>
      <pre tabIndex={0} role="region" aria-label="Licence notice">{sample.notice}</pre>
    </details>
  )
}

const SAVED = 'cassandra-check' // the texts and the running job; survives a visit to another page
type Saved = { job: string; report: string; source: string; filename: string }
const restore = (): Partial<Saved> => {
  try {
    return JSON.parse(sessionStorage.getItem(SAVED) ?? '{}')
  } catch {
    return {}
  }
}

function Form({ onResult, sentTo }: { onResult: (r: Shown) => void; sentTo: string }) {
  const [saved] = useState(restore)
  const [report, setReport] = useState(saved.report ?? '')
  const [source, setSource] = useState(saved.source ?? '')
  const [filename, setFilename] = useState(saved.filename ?? 'Contract.sol')
  const [job, setJob] = useState(saved.job ?? '')
  const [empty, setEmpty] = useState({ report: false, source: false })
  const [badFile, setBadFile] = useState('')
  const form = useRef<HTMLFormElement>(null)
  const [seconds, setSeconds] = useState(0)
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const busy = sending || !!job

  useEffect(() => {
    if (!job) return
    const finish = () => {
      sessionStorage.removeItem(SAVED)
      setJob('')
    }
    const failed = (why: string) => {
      finish()
      setError(`Could not check this report. ${why}`)
    }
    return followJob(`/api/claims/${encodeURIComponent(job)}`, {
      seconds: setSeconds,
      failed,
      done: (raw) => {
        try {
          onResult({ filename, source, result: toClaimResult(raw) })
          finish()
        } catch (e) {
          failed((e as Error).message)
        }
      },
    })
  }, [job]) // the fields are read-only while a job runs

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (busy) return
    setBadFile('')
    setError('')
    const missing = { report: !report.trim(), source: !source.trim() }
    setEmpty(missing)
    if (missing.report || missing.source) return form.current?.querySelectorAll('textarea')[missing.report ? 0 : 1]!.focus()
    setSending(true)
    try {
      setSeconds(0)
      const started = await startJob('/api/claims', { report, contract: source })
      try {
        sessionStorage.setItem(SAVED, JSON.stringify({ job: started, report, source, filename } satisfies Saved))
      } catch { /* too large for the browser: the check still runs, it just does not survive leaving the page */ }
      setJob(started)
    } catch (e) {
      setError((e as Error).message)
    }
    setSending(false)
  }
  const choose = async (file: File | undefined, put: (text: string, name: string) => void, field: string) => {
    if (!file) return
    setBadFile(field)
    if (file.size > MAX_UPLOAD) return setError(`${file.name} is larger than 200 kB.`)
    const text = await file.text().catch(() => null)
    if (text === null) return setError(`${file.name} could not be read.`)
    put(text, file.name)
    setEmpty({ report: false, source: false })
    setBadFile('')
    setError('')
  }
  const input = (field: 'report' | 'source', label: string, accept: string, hint: string, value: string, put: (text: string, name?: string) => void): ReactNode => (
    <div
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => { e.preventDefault(); if (!busy) void choose(e.dataTransfer.files[0], put, field) }}
    >
      <label className="field">{label}<textarea rows={8} spellCheck={false} autoCapitalize="off" readOnly={busy} placeholder={hint} value={value} aria-invalid={empty[field]} aria-describedby={`${field}-empty`} onChange={(e) => { put(e.target.value); setEmpty({ ...empty, [field]: false }) }} /></label>
      <p id={`${field}-empty`} className="field-error">{empty[field] && `Paste the ${field === 'report' ? 'report' : 'contract'}, or choose a file.`}</p>
      <label className="file"><input type="file" accept={accept} disabled={busy} aria-label={`${label}: choose a file`} aria-invalid={badFile === field} aria-describedby={badFile === field ? 'check-error' : undefined} onChange={(e) => { void choose(e.target.files?.[0], put, field); e.target.value = '' }} /><span>Choose or drop a file</span></label>
    </div>
  )

  return (
    <form ref={form} className="check-form" onSubmit={submit} aria-label="Check another audit">
      {input('report', "Other tool's report", '.md,.txt,.markdown', 'Paste the report as text', report, setReport)}
      {input('source', 'Solidity contract', '.sol', 'Paste the contract it is about', source, (text, name) => { setSource(text); if (name) setFilename(name) })}
      <div className="live-go">
        <button type="submit" className="button" aria-disabled={busy}>{busy ? 'Checking' : 'Check quotes'}</button>
        <p>
          <span role="status">{busy ? 'A model is listing the claims. Then code compares the quotes.' : ''}</span>
          {busy && <span aria-hidden="true"> {seconds} s</span>}
        </p>
        <p id="check-error" role="alert" className="report-error">{error}</p>
      </div>
      <p className="fine">The report is sent to {sentTo}. The contract stays on your computer.</p>
    </form>
  )
}

/** The line where `Contract.name` starts, only to scroll there. 0 if it is not found. */
function startOf(fn: string, lines: string[]): number {
  const [contract, name] = fn.split('.').map((s) => s.replace(/\$/g, '\\$'))
  const from = lines.findIndex((l) => new RegExp(`\\b(contract|library|interface)\\s+${contract}\\b`).test(l))
  return lines.findIndex((l, i) => i > from && new RegExp(`\\b(function|modifier)\\s+${name}(?![\\w$])|^\\s*${name}\\s*\\(`).test(l)) + 1
}

function Result({ shown: { filename, source, result } }: { shown: Shown }) {
  const { functions, rows, named, dropped } = result
  const names = Object.keys(functions)
  const [open, setOpen] = useState<string | null>(names.find((f) => functions[f] === VERIFIED) ?? names[0] ?? null)
  const answer = useRef<HTMLDivElement>(null)
  const clicked = useRef(false)
  const lines = useMemo(() => splitLines(source), [source])
  // Closing the row above moves this one, so keep its answer in sight.
  useEffect(() => { if (clicked.current) answer.current?.scrollIntoView({ block: 'nearest' }) }, [open])
  const about = (fn: string) => rows.filter((r) => r.function === fn)
  const matched = open ? [...new Set(about(open).flatMap((r) => r.matched_lines))].sort((a, b) => a - b) : []
  const code = useLineInView(matched[0] ?? (open ? startOf(open, lines) : 0), open)

  const grid = useRef<HTMLDivElement>(null)
  const threads = useRef<SVGPathElement>(null)
  const stacked = useMedia('(max-width: 1023px)')
  // A thread runs from each quoted line to the same line in the code window, as in the demo.
  useLayoutEffect(() => {
    const [box, view, path] = [grid.current, code.current, threads.current]
    if (!box || !view || !path) return
    const place = () => {
      const o = box.getBoundingClientRect()
      const v = view.getBoundingClientRect()
      const d = [...answer.current?.querySelectorAll<HTMLElement>('mark[data-for]') ?? []].map((mark) => {
        const line = view.querySelector(`[data-line="${mark.dataset.for}"]`)!.getBoundingClientRect()
        const q = mark.getClientRects()[0]!
        const y = line.top + line.height / 2
        const to = q.top + q.height / 2
        if (y < v.top || y > v.bottom || (stacked && to < v.bottom)) return '' // scrolled out of the window, or under it
        const x = v.right - o.left
        const knot = (at: number) => `M${at - 3} ${y - o.top - 3}h6v6h-6zM${at - 1} ${y - o.top - 1}h2v2h-2z` // solid, though the path has no fill
        if (stacked) return `M${q.right - o.left} ${to - o.top}H${x - 7}V${y - o.top}${knot(x - 7)}`
        const end = q.left - o.left
        const mid = (x + end) / 2
        return `M${x} ${y - o.top}C${mid} ${y - o.top} ${mid} ${to - o.top} ${end} ${to - o.top}${knot(x)}`
      })
      path.setAttribute('d', d.join(''))
    }
    place()
    const resize = new ResizeObserver(place)
    for (const el of [box, view]) resize.observe(el)
    // Capture also hears the code window, which scrolls on its own.
    window.addEventListener('scroll', place, { passive: true, capture: true })
    return () => {
      resize.disconnect()
      window.removeEventListener('scroll', place, { capture: true })
    }
  }, [open, stacked, source, code])

  const verified = names.filter((f) => functions[f] === VERIFIED).length
  const claimed = names.filter((f) => functions[f] && functions[f] !== VERIFIED).length
  const fits = new Set(rows.filter((r) => r.verdict === VERIFIED).map((r) => r.said)) // one claim may be about two functions
  const misfits = rows.filter((r) => MISFITS.includes(r.verdict) || (r.verdict === ELSEWHERE && !fits.has(r.said)))

  const reason = (fn: string): string => {
    const verdict = functions[fn]
    if (!verdict) return named.includes(fn) ? 'The report only mentions the name' : 'Not in the report'
    if (verdict !== VERIFIED) return verdict
    // One proven claim must not hide an unproven one about the same function.
    const of = (proven: boolean) => new Set(about(fn).filter((r) => (r.verdict === VERIFIED) === proven).flatMap((r) => r.bug_classes))
    const proven = of(true)
    const rest = [...of(false)].filter((c) => !proven.has(c))
    return `Verified: ${classes(proven) || 'kind of bug not stated'}${rest.length ? `. Not verified: ${classes(rest)}` : ''}`
  }

  return (
    <>
      <div className="wrap check-sum">
        <p role="status"><b>{names.length} functions:</b> {verified} quote verified, {claimed} claimed without proof, {names.length - verified - claimed} no claim</p>
        <p>“Quote verified” means the report shows a real line from that function. It does not mean the function has no bugs.</p>
        {dropped > 0 && <p>{dropped} {dropped === 1 ? 'claim was' : 'claims were'} left out, because the model did not copy {dropped === 1 ? 'it' : 'them'} exactly from the report.</p>}
        {claimed > 0 && !verified && (
          <div className="report-fail">
            <p><b>No quotes could be verified.</b> To get a report that can be checked, add this to the other tool's prompt:</p>
            <Copy label="Copy the prompt" text={ASK} />
          </div>
        )}
      </div>
      <div className="wrap report-grid check-result" ref={grid}>
        <div className="report-source"><Code ref={code} source={source} filename={filename} marks={{ verified: matched, finding: [] }} /></div>
        <div className="report-body">
          <section aria-labelledby="functions-title">
            <h3 id="functions-title">Functions</h3>
            <ul className="fn-rows">
              {names.map((fn) => {
                const verdict = functions[fn]
                return (
                  <li key={fn}>
                    <button type="button" aria-expanded={open === fn} onClick={() => { clicked.current = true; setOpen(open === fn ? null : fn) }}>
                      <code>{shortName(fn, names)}</code>{' '}
                      <span className={verdict === VERIFIED ? 'tag tag-checked' : verdict ? 'tag tag-gap' : 'tag'}>
                        <span>{verdict === VERIFIED ? 'Quote verified' : verdict ? 'Claimed without proof' : 'No claim'}</span>
                      </span>{' '}
                      <span className="fn-why">{reason(fn)}</span>
                    </button>
                    {open === fn && (
                      <div className="detail" ref={answer}>
                        {about(fn).length ? about(fn).map((r, i) => <Said key={i} row={r} lines={lines} />) : <p>The report says nothing about this function that could be checked.</p>}
                      </div>
                    )}
                  </li>
                )
              })}
            </ul>
          </section>
          <section aria-labelledby="misfits-title">
            <h3 id="misfits-title">Claims that do not fit the file</h3>
            {misfits.length ? misfits.map((r, i) => (
              <div key={i} className="misfit"><p><code>{r.function}</code></p><Said row={r} /></div>
            )) : <p>None. No quote was missing from the file or placed in the wrong function.</p>}
          </section>
        </div>
        <svg className="check-threads" aria-hidden="true"><path key={open} ref={threads} /></svg>
      </div>
    </>
  )
}

const bare = (text: string) => text.replace(/\s+/g, '')

/** With `lines`, each quoted line that was found is marked and carries its line number. */
function Said({ row, lines }: { row: ClaimRow; lines?: string[] }) {
  const proven = row.verdict === VERIFIED
  const found = (quote: string) => bare(quote).length > 3 ? lines && row.matched_lines.find((n) => bare(lines[n - 1] ?? '').includes(bare(quote))) : undefined
  return (
    <div className="said">
      <p className="claim-state">
        <span className={proven ? 'tag tag-checked' : 'tag tag-gap'}><span>{row.verdict}</span></span>{' '}
        <span className="finding-class">{row.kind === 'bug' ? 'Says there is a bug' : 'Says it is fine'}{row.bug_classes.length > 0 && `: ${classes(row.bug_classes)}`}</span>
      </p>
      <blockquote>{flat(row.said)}</blockquote>
      {row.quotes.length > 0 && <pre tabIndex={0} role="region" aria-label="Code the report quotes">{row.quotes.map((q) => q.trim()).join('\n').split('\n').map((q, i) => {
        const line = found(q)
        return <Fragment key={i}>{i > 0 && '\n'}{line ? <><mark data-for={line}>{q}</mark><span className="visually-hidden"> (line {line})</span></> : q}</Fragment>
      })}</pre>}
      {row.matched_lines.length > 0 && <p className="finding-extra">Found on {row.matched_lines.length > 1 ? 'lines' : 'line'} {row.matched_lines.join(', ')}</p>}
    </div>
  )
}
