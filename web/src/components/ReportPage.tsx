import * as m from 'motion/react-m'
import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import { loadSample, parseBundle, type Sample } from '../lib/load.ts'
import { buildMatrix, className, findingFn, isRejected, shortName } from '../lib/matrix.ts'
import { reducedMotion, useMedia } from '../lib/media.ts'
import type { Bundle, Finding } from '../lib/types.ts'
import { Claim, statusLabel } from './Claim.tsx'
import { Code, type Marks } from './Code.tsx'
import { SiteNav } from './Hero.tsx'
import { Footer } from './Landing.tsx'
import { LiveAudit } from './LiveAudit.tsx'
import { Legend, Matrix, type Pick } from './Matrix.tsx'

const MAX_FILE = 5_000_000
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

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false) }}
      onDrop={(e) => { e.preventDefault(); setDragging(false); void openFiles(e.dataTransfer.files) }}
    >
      <header className="report-top">
        <SiteNav />
        <div className="wrap report-open">
          <div className="choices" role="group" aria-label="Choose a report">
            {([['healthy', 'All agents worked'], ['broken', 'One agent failed']] as const).map(([name, label]) => (
              <button key={name} type="button" aria-pressed={origin === name} onClick={() => openSample(name)}>{label}</button>
            ))}
          </div>
          <label className={dragging ? 'file dragging' : 'file'}>
            <input type="file" accept=".json,.sol" multiple onChange={(e) => { void openFiles(e.target.files); e.target.value = '' }} />
            <span>{dragging ? 'Drop it here' : 'Open or drop your own report'}</span>
          </label>
          <p role="alert" className="report-error">{error}</p>
        </div>
        <LiveAudit onResult={(b) => show(b, 'own')} onReady={() => setReady(true)} />
      </header>
      <main>
        {bundle && ready ? <Viewer key={opened} bundle={bundle} openFiles={openFiles} /> : (
          <div className="wrap report-empty">{ready && <><h1>Audit report</h1><p>{error ? 'No report is open.' : 'Loading the report.'}</p></>}</div>
        )}
      </main>
      <Footer />
    </div>
  )
}

function Viewer({ bundle, openFiles }: { bundle: Bundle; openFiles: (f: FileList | null) => void }) {
  const { report, source, filename } = bundle
  const matrix = useMemo(() => buildMatrix(report, source), [report, source])
  const cells = matrix.rows.flat()
  const kept = report.findings.filter((f) => !isRejected(f))
  const rejected = report.findings.filter(isRejected)
  const proven = cells.filter((c) => c.state === 'checked').length

  const [pick, setPick] = useState<Pick | null>(() => cells.find((c) => c.state !== 'checked') ?? cells.find((c) => c.findings.length) ?? cells[0] ?? null)
  const [focus, setFocus] = useState<Finding | null>(null)
  const cell = pick && cells.find((c) => c.surface === pick.surface && c.fn === pick.fn)
  const calm = useMedia(reducedMotion)
  const code = useRef<HTMLDivElement>(null)

  const marks: Marks = focus
    ? { verified: [], finding: focus.lines }
    : { verified: cell?.state === 'checked' ? cell.evidence.map((e) => e.line) : [], finding: cell?.findings.flatMap((f) => f.lines) ?? [] }
  const target = marks.verified[0] ?? marks.finding[0]

  useEffect(() => {
    const box = code.current
    const line = target && box?.querySelector<HTMLElement>(`[data-line="${target}"]`)
    if (!box || !line) return
    const top = line.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop
    box.scrollTo({ top: top - box.clientHeight / 2 + line.clientHeight / 2, behavior: calm ? 'auto' : 'smooth' })
  }, [target, pick, focus, calm])

  const showFinding = (f: Finding) => { setFocus(f); setPick({ surface: f.bug_class, fn: findingFn(f) }) }
  const card = (f: Finding, extra?: ReactNode) => (
    <article key={report.findings.indexOf(f)} className={`finding-card${focus === f ? ' on' : ''}${isRejected(f) ? ' rejected' : ''}`}>
      <p className="claim-state">
        <span className={isRejected(f) ? 'tag' : 'tag tag-bug'}>{f.severity} severity</span>
        <span className="tag">{isRejected(f) ? 'Rejected by the judge' : statusLabel(f.status)}</span>
        <span className="finding-class">{className(f.bug_class)}</span>
      </p>
      <h3>{f.title}</h3>
      <p className="finding-where">
        <code>{findingFn(f)}</code>
        {f.lines.length > 0 && (source
          ? <button type="button" className="link" aria-pressed={focus === f} onClick={() => showFinding(f)}>Show {f.lines.length > 1 ? 'lines' : 'line'} {f.lines.join(', ')}</button>
          : <span>{f.lines.length > 1 ? 'lines' : 'line'} {f.lines.join(', ')}</span>)}
      </p>
      <p>{isRejected(f) ? f.explanation.split('\nJudge: ')[0] : f.explanation}</p>
      {extra}
      {f.poc_path && <p className="finding-extra"><b>Exploit test</b> <code>{f.poc_path}</code></p>}
      {f.references.length > 0 && <p className="finding-extra"><b>Similar past bugs</b> {f.references.map((r) => <code key={r}>{r}</code>)}</p>}
    </article>
  )

  return (
    <>
      <div className="wrap report-head">
        <h1>{filename}</h1>
        <p className="report-sum" role="status">
          <b>{plural(kept.length, 'finding')}</b>
          <span><b>{proven} of {cells.length}</b> checks have a verified quote</span>
          {report.seconds > 0 && <span>{Math.round(report.seconds)} s</span>}
          {report.input_tokens > 0 && <span>{report.input_tokens.toLocaleString('en')} tokens in, {report.output_tokens.toLocaleString('en')} out</span>}
        </p>
        {report.error && <p className="report-fail"><b>Part of this audit failed.</b> {report.error}</p>}
      </div>
      <div className="wrap report-grid">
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
            {cells.length ? (
              <>
                <p>Pick a cell to see its quote, or why there is none. Arrow keys move between cells.</p>
                <Matrix data={matrix} selected={pick} onSelect={(p) => { setPick(p); setFocus(null) }} caption="Coverage: bug classes by function" />
                <Legend />
                <div className="detail" aria-live="polite">
                  {cell ? (
                    <m.div key={`${cell.surface}/${cell.fn}`} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }}>
                      <Claim cell={cell} name={shortName(cell.fn, matrix.functions)} />
                    </m.div>
                  ) : <p className="empty">This pair is not in the grid.</p>}
                </div>
              </>
            ) : <p>The report lists no functions, so there is nothing to show as checked.</p>}
          </section>

          <section aria-labelledby="findings-title">
            <h2 id="findings-title">Findings</h2>
            {kept.length ? kept.map((f) => card(f)) : <p>No findings in this report. That does not mean the contract has no bugs: look at what was not checked.</p>}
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
              return card(f, note && <p className="judge"><b>Judge</b> {note}</p>)
            }) : <p>The judge rejected nothing in this run.</p>}
          </section>
        </div>
      </div>
    </>
  )
}
