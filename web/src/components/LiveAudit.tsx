import { type FormEvent, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { followJob, liveProvider, MAX_UPLOAD, startJob, toBundle } from '../lib/load.ts'
import type { Bundle } from '../lib/types.ts'

const JOB = 'cassandra-audit' // "id filename"; survives a reload or a visit to another page
type SavedReport = { id: string; filename: string; time: string }

/** Only shown when the local API says it can run audits. */
export function LiveAudit({ onResult, onReady }: { onResult: (b: Bundle) => void; onReady: () => void }) {
  const [live, setLive] = useState('')
  const [open, setOpen] = useState(false)
  const [filename, setFilename] = useState('Contract.sol')
  const [source, setSource] = useState('')
  const [path, setPath] = useState('')
  const [job, setJob] = useState<string | null>(null)
  const [seconds, setSeconds] = useState(0)
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const [reports, setReports] = useState<SavedReport[]>([])
  const [historyVersion, setHistoryVersion] = useState(0)
  const done = useRef(onResult)
  done.current = onResult
  const ready = useRef(onReady)
  const waiting = useRef<HTMLHeadingElement>(null)
  const summary = useRef<HTMLElement>(null)
  const sent = useRef(false) // a run picked up after a reload must not take the focus
  const [id, target] = job?.split(' ') ?? []

  useEffect(() => {
    void liveProvider().then((yes) => {
      setLive(yes)
      const saved = yes && sessionStorage.getItem(JOB)
      if (saved) {
        setJob(saved)
        setOpen(true)
      }
      ready.current()
    })
  }, [])

  useEffect(() => {
    if (!live) return
    const controller = new AbortController()
    void fetch('/api/reports', { signal: controller.signal }).then(async (res) => {
      if (!res.ok) return
      const list = await res.json() as SavedReport[]
      if (!controller.signal.aborted) setReports(list)
    }).catch(() => {})
    return () => controller.abort()
  }, [live, historyVersion])

  useEffect(() => {
    if (!id) return
    const finish = () => {
      sessionStorage.removeItem(JOB)
      setJob(null)
      setHistoryVersion((version) => version + 1)
    }
    const failed = (why: string) => {
      finish()
      setError(`The audit failed. ${why} ${source || path ? 'Your contract is still in the form. Try again.' : 'Try again.'}`)
    }
    return followJob(`/api/audits/${encodeURIComponent(id)}`, {
      seconds: setSeconds,
      failed,
      done: (result) => {
        try {
          const bundle = toBundle(result)
          finish()
          setNote('Done. The report is open below.')
          done.current(bundle)
        } catch (e) {
          failed((e as Error).message)
        }
      },
    })
  }, [id])

  // The field that had the focus is gone once the audit runs.
  useEffect(() => {
    if (job && sent.current && document.activeElement === document.body) waiting.current?.focus({ preventScroll: true })
  }, [job])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (job || sending) return
    setSending(true)
    setNote('')
    setError('')
    try {
      const file = path.trim().replace(/^"|"$/g, '')
      const name = file ? file.split(/[\\/]/).pop()! : filename.trim()
      const started = `${await (file ? startJob('/api/file-audits', { path: file }) : startJob('/api/audits', { filename: name, source }))} ${name}`
      sessionStorage.setItem(JOB, started)
      setSeconds(0)
      sent.current = true
      setJob(started)
    } catch (e) {
      setError((e as Error).message)
    }
    setSending(false)
  }

  const choose = async (file: File | undefined) => {
    if (!file) return
    if (file.size > MAX_UPLOAD) return setError(`${file.name} is larger than 200 kB.`)
    setFilename(`${file.name.replace(/\.sol$/i, '').replace(/[^A-Za-z0-9_-]/g, '_').slice(0, 80)}.sol`)
    setSource(await file.text())
    setError('')
  }

  const openReport = async ({ id, filename }: SavedReport) => {
    setError('')
    try {
      const res = await fetch(`/api/reports/${id}`)
      if (!res.ok) throw new Error()
      const saved = toBundle(await res.json())
      flushSync(() => done.current(saved))
      // The list is far below the report's name and summary, so go there, or nothing seems to happen.
      const title = document.querySelector('h1')!
      title.tabIndex = -1
      title.focus({ preventScroll: true })
      scrollTo(0, 0)
    } catch {
      setError(`Could not open the report on ${filename}.`)
    }
  }

  const deleteReport = async ({ id, filename }: SavedReport, button: HTMLButtonElement) => {
    setError('')
    try {
      const res = await fetch(`/api/reports/${id}`, { method: 'DELETE' })
      if (!res.ok) throw new Error()
      // Move focus before the row disappears.
      const focused = document.activeElement
      if (focused === document.body || button.closest('li')?.contains(focused)) summary.current?.focus({ preventScroll: true })
      setReports((list) => list.filter((report) => report.id !== id))
      setHistoryVersion((version) => version + 1)
      setNote(`Deleted the report on ${filename}.`)
    } catch {
      setError(`Could not delete the report on ${filename}.`)
    }
  }

  if (!live) return null
  return (
    <details className="live" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary ref={summary}>Audit your own contract</summary>
      <form className="live-form" onSubmit={submit} onDrop={(e) => { if (!job && !sending) void choose(e.dataTransfer.files[0]) }} aria-label="Audit your own contract">
        {job ? (
          <div className="waiting">
            <h2 ref={waiting} tabIndex={-1}>Audit running for {target ?? 'your contract'}</h2>
            <p>Small contracts have taken about two minutes. The report opens here when the run ends. There is no step by step progress to show.</p>
            <p className="waiting-time" aria-hidden="true">{seconds} s</p>
          </div>
        ) : (
          <div className="live-fields">
            <p id="live-notice">Your contract's source is sent to {live}. So is the code it imports.</p>
            <p>Reports and their contract source are kept on this computer.</p>
            <label className="field">Path of a contract in your project<input type="text" value={path} spellCheck={false} placeholder="C:\code\vault\src\Vault.sol" aria-describedby="path-help" onChange={(e) => setPath(e.target.value)} /></label>
            <p id="path-help">Best when the contract imports other files: they are found next to it. Leave it empty to paste one file.</p>
            <label className="field">File name<input type="text" value={filename} required={!path} disabled={!!path} pattern="[A-Za-z0-9_\-]{1,80}\.sol" title="Letters, digits, - or _, ending in .sol" onChange={(e) => setFilename(e.target.value)} /></label>
            <label className="field">Source<textarea value={source} required={!path} disabled={!!path} rows={7} spellCheck={false} autoCapitalize="off" placeholder="Paste Solidity here" onChange={(e) => setSource(e.target.value)} /></label>
            <label className="file"><input type="file" accept=".sol" onChange={(e) => { void choose(e.target.files?.[0]); e.target.value = '' }} /><span>Choose or drop a .sol file</span></label>
          </div>
        )}
        <div className="live-go">
          {/* Not `disabled`: that would throw keyboard focus back to the top of the page. */}
          <button type="submit" className="button" aria-disabled={!!job || sending}>{job ? 'Audit running' : 'Start the audit'}</button>
          <p role="status">{job && <span className="visually-hidden">Audit running. Small contracts have taken about two minutes.</span>}{note}</p>
          <p role="alert" className="report-error">{error}</p>
        </div>
      </form>
      {reports.length > 0 && (
        <section className="live-reports" aria-labelledby="earlier-reports">
          <h2 id="earlier-reports">Earlier reports</h2>
          <ul role="list">
            {reports.map((report) => (
              <li key={report.id}>
                <div>
                  <strong>{report.filename}</strong>
                  <time dateTime={report.time}>{new Date(report.time).toLocaleString()}</time>
                </div>
                <div className="live-report-actions">
                  <button type="button" className="link" aria-label={`Open the report on ${report.filename}, ${new Date(report.time).toLocaleString()}`} onClick={() => void openReport(report)}>Open</button>
                  <button type="button" className="link" aria-label={`Delete the report on ${report.filename}, ${new Date(report.time).toLocaleString()}`} onClick={(e) => void deleteReport(report, e.currentTarget)}>Delete</button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </details>
  )
}
