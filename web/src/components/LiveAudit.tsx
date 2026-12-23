import { type FormEvent, useEffect, useRef, useState } from 'react'
import { toBundle } from '../lib/load.ts'
import type { Bundle } from '../lib/types.ts'

const JOB = 'cassandra-audit' // survives a reload or a visit to the landing page
type Answer = { error?: string; id?: string; status?: string; seconds?: number; result?: unknown }

const read = async (res: Response): Promise<Answer> => (await res.json().catch(() => ({}))) as Answer

/** Only shown when the local API says it can run audits. */
export function LiveAudit({ onResult, onReady }: { onResult: (b: Bundle) => void; onReady: () => void }) {
  const [live, setLive] = useState(false)
  const [filename, setFilename] = useState('Contract.sol')
  const [source, setSource] = useState('')
  const [job, setJob] = useState<string | null>(null)
  const [seconds, setSeconds] = useState(0)
  const [note, setNote] = useState('')
  const [sending, setSending] = useState(false)
  const done = useRef(onResult)
  done.current = onResult
  const ready = useRef(onReady)

  useEffect(() => {
    fetch('/api/config', { signal: AbortSignal.timeout(2000) })
      .then((r) => (r.ok ? r.json() : null))
      .then((c: { live?: unknown } | null) => {
        if (c?.live !== true) return
        setLive(true)
        setJob(sessionStorage.getItem(JOB))
      })
      .catch(() => {}) // no local API: the form stays hidden
      .finally(() => ready.current())
  }, [])

  useEffect(() => {
    if (!job) return
    let timer = 0
    let stopped = false
    let misses = 0
    const finish = (text: string) => {
      sessionStorage.removeItem(JOB)
      setJob(null)
      setNote(text)
    }
    const poll = async () => {
      try {
        const res = await fetch(`/api/audits/${encodeURIComponent(job)}`)
        const a = await read(res)
        if (stopped) return
        if (res.status === 404) return finish('That audit is no longer in memory. Start it again.')
        if (!res.ok) throw new Error(a.error)
        misses = 0
        setSeconds(Math.round(a.seconds ?? 0))
        if (a.status === 'error') return finish(`The audit failed. ${a.error ?? ''}`)
        if (a.status === 'done') {
          let bundle: Bundle
          try {
            bundle = toBundle(a.result)
          } catch (e) {
            return finish((e as Error).message)
          }
          finish('Done. The report is open below.')
          return done.current(bundle)
        }
      } catch {
        if (stopped) return
        if (++misses >= 5) return finish('Lost contact with the local server.')
      }
      timer = window.setTimeout(poll, 2000)
    }
    void poll()
    return () => {
      stopped = true
      clearTimeout(timer)
    }
  }, [job])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setSending(true)
    setNote('')
    try {
      const res = await fetch('/api/audits', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename: filename.trim(), source }),
      })
      const a = await read(res)
      if (res.ok && a.id) {
        sessionStorage.setItem(JOB, a.id)
        setSeconds(0)
        setJob(a.id)
      } else if (res.status === 409) setNote('Another audit is running. Wait for it to finish, then try again.')
      else setNote(`Could not start: ${a.error ?? `the server answered ${res.status}`}.`)
    } catch {
      setNote('Could not reach the local server.')
    }
    setSending(false)
  }

  const choose = async (file: File | undefined) => {
    if (!file) return
    if (file.size > 200_000) return setNote('This file is larger than 200 kB.')
    setFilename(`${file.name.replace(/\.sol$/i, '').replace(/[^A-Za-z0-9_-]/g, '_').slice(0, 80)}.sol`)
    setSource(await file.text())
    setNote('')
  }

  if (!live) return null
  return (
    <details className="live" open={job ? true : undefined}>
      <summary className="wrap">Audit your own contract</summary>
      <form className="wrap" onSubmit={submit} aria-label="Audit your own contract">
      <div className="live-side">
        <p id="live-notice">Your contract's source is sent to the AI model provider used by your local Codex login.</p>
        <label className="file"><input type="file" accept=".sol" disabled={!!job} onChange={(e) => { void choose(e.target.files?.[0]); e.target.value = '' }} /><span>Choose a .sol file</span></label>
      </div>
      <div className="live-main">
        <label>File name<input type="text" value={filename} required pattern="[A-Za-z0-9_\-]{1,80}\.sol" title="Letters, digits, - or _, ending in .sol" disabled={!!job} onChange={(e) => setFilename(e.target.value)} /></label>
        <label>Source<textarea value={source} required rows={7} spellCheck={false} autoCapitalize="off" disabled={!!job} placeholder="Paste Solidity here" onChange={(e) => setSource(e.target.value)} /></label>
        <div className="live-go">
          <button type="submit" className="button" disabled={!!job || sending} aria-describedby="live-notice">{job ? 'Audit running' : 'Start the audit'}</button>
          <p><span role="status">{job ? 'Running. Small contracts have taken about two minutes.' : note}</span>{job && <span aria-hidden="true"> {seconds} s</span>}</p>
        </div>
      </div>
      </form>
    </details>
  )
}
