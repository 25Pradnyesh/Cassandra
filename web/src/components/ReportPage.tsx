import { type DragEvent, type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import { loadSample, parseBundle, type Sample } from '../lib/load.ts'
import { buildMatrix, type Cell, className, findingFn, isNote, isRejected, type Matrix as Data, shortName, STATE_LABEL } from '../lib/matrix.ts'
import { reducedMotion, useLineInView, useMedia } from '../lib/media.ts'
import { useThreads } from '../lib/threads.ts'
import type { Bundle, Finding } from '../lib/types.ts'
import { Claim, statusLabel } from './Claim.tsx'
import { Code, type Marks } from './Code.tsx'
import { Footer } from './Footer.tsx'
import { LiveAudit } from './LiveAudit.tsx'
import { describe, Legend, Matrix, type Pick } from './Matrix.tsx'
import { SiteNav } from './Nav.tsx'

const MAX_FILE = 5_000_000
const MINOR = ['low', 'informational', 'info', 'note']
const isMinor = (f: Finding) => isNote(f) || MINOR.includes(f.severity.toLowerCase())
/** 'audit:compound-2:f15:description:2' is a passage of one finding in a public audit report. */
const refName = (r: string) => r.replace(/^audit:([^:]+):f(\d+):.*$/, '$1 audit, finding $2')
// The audit form takes its own files.
const inForm = (e: DragEvent) => !!(e.target as Element).closest('.live-form')
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

export function ReportPage({ sample }: { sample: Sample }) {
  const [bundle, setBundle] = useState<Bundle | null>(null)
  const [origin, setOrigin] = useState<Sample | 'own'>(sample)
  const [error, setError] = useState('')
  const [dragging, setDragging] = useState(false)
  const [ready, setReady] = useState(false) // the live form may appear above the report, so wait for it
  const [opened, setOpened] = useState(0)
  const request = useRef(0)

  const show = (b: Bundle, from: Sample | 'own') => {
    request.current++ // a slower sample must not replace what was just opened
    setBundle(b)
    setOpened(request.current)
    setOrigin(from)
    setError('')
  }
  const openSample = (name: Sample) => {
    const id = ++request.current
    setError('')
    loadSample(name).then(
      (b) => id === request.current && show(b, name),
      (e: Error) => id === request.current && setError(e.message),
    )
  }
  useEffect(() => openSample(sample), [sample])

  const openFiles = async (files: FileList | null) => {
    const picked = [...(files ?? [])]
    try {
      if (picked.some((f) => f.size > MAX_FILE)) throw new Error('This file is larger than 5 MB.')
      const json = picked.find((f) => /\.json$/i.test(f.name))
      const sol = picked.find((f) => /\.sol$/i.test(f.name))
      if (!json && !sol) throw new Error('Choose a report .json file, and its .sol file if you have it.')
      const base = json ? parseBundle(await json.text()) : bundle
      if (!base) throw new Error('Open a report first, then its .sol file.')
      show(sol ? { ...base, source: await sol.text() } : base, 'own')
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const matrix = useMemo(() => bundle && buildMatrix(bundle.report, bundle.source), [bundle])

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDragging(!inForm(e)) }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false) }}
      onDrop={(e) => { e.preventDefault(); setDragging(false); if (!inForm(e)) void openFiles(e.dataTransfer.files) }}
    >
      <header className="page-top">
        <div className="page-card">
          <SiteNav />
          <div className="page-head">
            <img className="page-art" src="/art/owl.avif" alt="" loading="lazy" />
            <h1>{bundle?.filename ?? 'Audit report'}</h1>
            {/* Stays mounted, so opening another report is announced. */}
            <p className="report-sum" role="status">{bundle && matrix ? <Summary bundle={bundle} matrix={matrix} /> : error ? 'No report is open.' : 'Loading the report.'}</p>
            {bundle?.report.error && <p className="report-fail"><b>Part of this audit failed, so its checks were not done.</b>{origin === 'broken' && ' We caused this failure on purpose, to show how the report handles it.'} <code>{bundle.report.error}</code></p>}
            <div className="report-open">
              <nav className="choices" aria-label="Sample reports">
                {([['healthy', '#/report', 'All agents worked'], ['broken', '#/report/broken', 'One agent made to fail']] as const).map(([name, href, label]) => (
                  // With the sample already in the address nothing would change, so open it here.
                  <a key={name} href={href} aria-current={origin === name ? 'page' : undefined} onClick={() => name === sample && openSample(name)}>{label}</a>
                ))}
              </nav>
              <label className={dragging ? 'file dragging' : 'file'}>
                <input type="file" accept=".json,.sol" multiple onChange={(e) => { void openFiles(e.target.files); e.target.value = '' }} />
                <span>{dragging ? 'Drop it here' : 'Open or drop your own report'}</span>
              </label>
              <p role="alert" className="report-error">{error}</p>
            </div>
            <LiveAudit onResult={(b) => show(b, 'own')} onReady={() => setReady(true)} />
          </div>
        </div>
      </header>
      <main>
        {bundle && matrix && ready ? <Viewer key={opened} bundle={bundle} matrix={matrix} openFiles={openFiles} /> : <div className="report-empty" />}
      </main>
      <Footer />
    </div>
  )
}

function Summary({ bundle: { report, source }, matrix }: { bundle: Bundle; matrix: Data }) {
  const kept = report.findings.filter((f) => !isRejected(f))
  const notes = kept.filter(isNote).length
  const cells = matrix.rows.flat()
  return (
    <>
      <button type="button" className="link" onClick={() => {
        const title = document.getElementById('findings-title')
        title?.scrollIntoView()
        title?.focus({ preventScroll: true })
      }}><b>{plural(kept.length - notes, 'finding')}</b></button>
      {notes > 0 && <span>{plural(notes, 'note')}</span>}
      <span>{!source && 'The report says '}<b>{cells.filter((c) => c.state === 'checked').length} of {cells.length}</b> {source ? 'checks have a verified quote' : 'checks were done'}</span>
      {report.seconds > 0 && <span>{Math.round(report.seconds)} s</span>}
      {report.input_tokens > 0 && <span>{report.input_tokens.toLocaleString('en')} tokens in, {report.output_tokens.toLocaleString('en')} out</span>}
    </>
  )
}

/** Phones: one function at a time, so nothing scrolls sideways. The answer opens under the row that was tapped. */
function FunctionList({ data, cell, onSelect, children }: { data: Data; cell: Cell; onSelect: (p: Pick) => void; children: ReactNode }) {
  const column = data.functions.indexOf(cell.fn)
  return (
    <>
      <label className="field">Function
        <select value={cell.fn} onChange={(e) => onSelect({ surface: cell.surface, fn: e.target.value })}>
          {data.functions.map((fn) => {
            const bugs = data.rows.some((r) => r[data.functions.indexOf(fn)]!.findings.some((f) => !isNote(f)))
            return <option key={fn} value={fn}>{shortName(fn, data.functions)}{bugs ? ' (bug reported)' : ''}</option>
          })}
        </select>
      </label>
      <ul className="fn-rows">
        {data.rows.map((row) => {
          const c = row[column]!
          const on = c.surface === cell.surface
          const bug = c.findings.some((f) => !isNote(f))
          return (
            <li key={c.surface}>
              <button type="button" aria-expanded={on} onClick={() => onSelect({ surface: c.surface, fn: c.fn })}>
                <span>{className(c.surface)}</span>{' '}
                <span className={`tag ${bug ? 'tag-bug' : c.state === 'checked' ? 'tag-checked' : 'tag-gap'}`}>
                  <span>{bug ? 'Bug reported' : c.label === STATE_LABEL.checked ? `Line ${c.evidence[0]!.line}` : c.label}</span>
                </span>
              </button>
              {on && children}
            </li>
          )
        })}
      </ul>
    </>
  )
}

function Viewer({ bundle, matrix, openFiles }: { bundle: Bundle; matrix: Data; openFiles: (f: FileList | null) => void }) {
  const { report, source, filename } = bundle
  const cells = matrix.rows.flat()
  const kept = report.findings.filter((f) => !isRejected(f))
  const bugs = kept.filter((f) => !isMinor(f))
  const minor = kept.filter(isMinor)
  const rejected = report.findings.filter(isRejected)

  const [pick, setPick] = useState<Pick | null>(() => cells.find((c) => c.state !== 'checked') ?? cells.find((c) => c.findings.some((f) => !isNote(f))) ?? cells[0] ?? null)
  const [focus, setFocus] = useState<Finding | null>(null)
  const cell = pick && cells.find((c) => c.surface === pick.surface && c.fn === pick.fn)
  const calm = useMedia(reducedMotion)
  const phone = useMedia('(max-width: 700px)')
  const narrow = useMedia('(max-width: 1023px)')
  const answer = useRef<HTMLDivElement>(null)
  const [picks, setPicks] = useState(0)

  const marks: Marks = focus
    ? { verified: isNote(focus) ? focus.lines : [], finding: isNote(focus) ? [] : focus.lines }
    : { verified: cell?.state === 'checked' ? cell.evidence.map((e) => e.line) : [], finding: cell?.findings.filter((f) => !isNote(f)).flatMap((f) => f.lines) ?? [] }
  const code = useLineInView(marks.verified[0] ?? marks.finding[0], focus ?? pick)
  const grid = useRef<HTMLDivElement>(null)
  const threads = useThreads(grid, code, focus ?? pick)

  const choose = (p: Pick) => { setPick(p); setFocus(null); setPicks(picks + 1) }
  // On small screens the answer would otherwise open out of sight.
  useEffect(() => {
    if (picks && narrow) answer.current?.scrollIntoView({ block: 'nearest', behavior: calm ? 'auto' : 'smooth' })
  }, [picks, narrow, calm])

  const showFinding = (f: Finding) => {
    setFocus(f)
    // Without this a screen reader stays on the button and never hears that the code moved.
    const line = code.current?.querySelector<HTMLElement>(`[data-line="${f.lines[0]}"]`)
    if (line) {
      line.tabIndex = -1
      line.focus({ preventScroll: true })
    }
    const own = cells.find((c) => c.surface === f.bug_class && c.fn === findingFn(f)) // a note may not be in the grid
    if (own) setPick(own)
  }
  const card = (f: Finding, Title: 'h3' | 'h4', extra?: ReactNode) => (
    <article key={report.findings.indexOf(f)} className={`finding-card${focus === f ? ' on' : ''}${isRejected(f) ? ' rejected' : ''}`}>
      <p className="claim-state">
        <span className={isRejected(f) || isNote(f) ? 'tag' : 'tag tag-bug'}>{isRejected(f) || isMinor(f) ? `${f.severity} severity` : 'Bug reported'}</span>
        <span className="tag">{isRejected(f) ? 'Rejected by the judge' : isNote(f) ? 'Note, not a bug' : statusLabel(f.status)}</span>
        <span className="finding-class">{className(f.bug_class)}</span>
      </p>
      <Title>{f.title}</Title>
      <p className="finding-where">
        <code>{findingFn(f)}</code>
        {f.lines.length > 0 && (source
          ? <button type="button" className="link" data-for={focus === f ? f.lines.join() : undefined} onClick={() => showFinding(f)}>Show {f.lines.length > 1 ? 'lines' : 'line'} {f.lines.join(', ')}</button>
          : <span>{f.lines.length > 1 ? 'lines' : 'line'} {f.lines.join(', ')}</span>)}
      </p>
      <p>{isRejected(f) ? f.explanation.split('\nJudge: ')[0] : f.explanation}</p>
      {extra}
      {f.poc_path && <p className="finding-extra"><b>Exploit test</b> <code>{f.poc_path}</code></p>}
      {f.references.length > 0 && <p className="finding-extra"><b>Similar past bugs</b> {[...new Set(f.references.map(refName))].join('; ')}</p>}
    </article>
  )

  const level = (f: Finding) => f.severity.toLowerCase()
  const groups = ([
    ['High severity', bugs.filter((f) => level(f) === 'high')],
    ['Medium severity', bugs.filter((f) => level(f) === 'medium')],
    ['Other severity', bugs.filter((f) => !['high', 'medium'].includes(level(f)))],
  ] as const).filter(([, found]) => found.length)
  const detail = cell && (
    <div className="detail" ref={answer}>
      <div key={`${cell.surface}/${cell.fn}`} className="fade rise">
        <Claim cell={cell} name={shortName(cell.fn, matrix.functions)} linked={!focus} />
      </div>
    </div>
  )

  return (
      <div className="wrap report-grid" ref={grid}>
        <div className="report-source">
          {source ? <Code ref={code} source={source} filename={filename} marks={marks} /> : (
            <div className="code no-source">
              <p>This report has no source in it, so its quotes cannot be compared here.</p>
              <label className="file"><input type="file" accept=".sol" onChange={(e) => openFiles(e.target.files)} /><span>Add {filename}</span></label>
            </div>
          )}
        </div>
        <div className="report-body">
          <section aria-labelledby="coverage-title">
            <h2 id="coverage-title">What was checked</h2>
            {cell ? (
              <>
                {/* Not inside the answer: on phones that moves to another row, and a new element is not announced. */}
                <p className="visually-hidden" role="status">{picks > 0 && describe(cell, shortName(cell.fn, matrix.functions))}</p>
                {!phone && detail}
                <p>{phone ? 'Choose a function, then tap a kind of bug to see its quote, or why there is none.' : 'Pick a cell to see its quote, or why there is none. Arrow keys move between cells.'}</p>
                {phone ? <FunctionList data={matrix} cell={cell} onSelect={choose}>{detail}</FunctionList> : (
                  <>
                    <Matrix data={matrix} selected={pick} onSelect={choose} caption="Coverage: bug classes by function" />
                    <Legend hasSource={!!source} />
                  </>
                )}
              </>
            ) : <p>The report lists no functions, so there is nothing to show as checked.</p>}
          </section>

          <section aria-labelledby="findings-title">
            <h2 id="findings-title" tabIndex={-1}>Findings</h2>
            {bugs.length ? groups.map(([title, found]) => (
              <div key={title} className="severity">
                <h3>{title} <span>{found.length}</span></h3>
                {found.map((f) => card(f, 'h4'))}
              </div>
            )) : <p>No high or medium findings in this report. That does not mean the contract has no bugs: look at what was not checked.</p>}
          </section>

          <section aria-labelledby="minor-title">
            <h2 id="minor-title">Minor findings</h2>
            {minor.length ? minor.map((f) => card(f, 'h3')) : <p>No minor findings in this report.</p>}
          </section>

          <section aria-labelledby="gaps-title">
            <h2 id="gaps-title">Other gaps</h2>
            {matrix.gaps.length ? (
              <dl className="gaps">{matrix.gaps.map((g, i) => (
                <div key={i}><dt>{className(g.surface)}</dt><dd>{g.checked ? 'Checked.' : 'Not checked.'} {g.reason}</dd></div>
              ))}</dl>
            ) : <p>None reported for Slither, the judge, references or imported files.</p>}
          </section>

          <section aria-labelledby="rejected-title">
            <h2 id="rejected-title">Rejected findings</h2>
            {rejected.length ? rejected.map((f) => {
              const note = f.explanation.split('\nJudge: ').slice(1).join('\nJudge: ')
              return card(f, 'h3', note && <p className="judge"><b>Judge</b> {note}</p>)
            }) : <p>The judge rejected nothing in this run.</p>}
          </section>
        </div>
        <svg className="threads" aria-hidden="true"><path key={focus ? report.findings.indexOf(focus) : `${pick?.surface}/${pick?.fn}`} ref={threads} /></svg>
      </div>
  )
}
