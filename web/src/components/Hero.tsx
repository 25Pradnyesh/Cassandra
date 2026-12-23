import gsap from 'gsap'
import { animate } from 'motion'
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { loadSample, type Sample } from '../lib/load.ts'
import { buildMatrix, type Cell, type Matrix as MatrixData, shortName, splitLines } from '../lib/matrix.ts'
import { reducedMotion, useMedia } from '../lib/media.ts'
import type { Bundle } from '../lib/types.ts'
import { Claim } from './Claim.tsx'
import { Code } from './Code.tsx'
import { Legend, Matrix, type Pick } from './Matrix.tsx'

type Point = { x: number; y: number }
type Loaded = { bundle: Bundle; matrix: MatrixData }

const BROKEN_CLASS = 'access_control'
const START: Pick = { surface: BROKEN_CLASS, fn: 'Treasury.setOwner' }

const threadPath = (a: Point, b: Point, stacked: boolean, sag = 0) => {
  if (stacked) {
    const mid = (a.y + b.y) / 2
    return `M${a.x} ${a.y}C${a.x} ${mid + sag} ${b.x} ${mid + sag} ${b.x} ${b.y}`
  }
  const mid = (a.x + b.x) / 2
  return `M${a.x} ${a.y}C${mid} ${a.y + sag} ${mid} ${b.y + sag} ${b.x} ${b.y}`
}

const cellAt = (matrix: MatrixData, p: Pick): Cell | undefined =>
  matrix.rows[matrix.surfaces.indexOf(p.surface)]?.[matrix.functions.indexOf(p.fn)]

/** The line to centre: the quote, or for an unproven cell any proven line of the same function. */
const focusLine = (matrix: MatrixData, cell: Cell) =>
  [cell, ...matrix.rows.map((r) => r[matrix.functions.indexOf(cell.fn)]!)].find((c) => c.state === 'checked')?.evidence[0]?.line ?? 1

export function Hero() {
  const [data, setData] = useState<Partial<Record<Sample, Loaded>>>({})
  const [error, setError] = useState('')
  const [broken, setBroken] = useState(false)
  const [pick, setPick] = useState(START)
  const stacked = useMedia('(max-width: 1023px)')
  const calm = useMedia(reducedMotion)

  useEffect(() => {
    let live = true
    for (const name of ['healthy', 'broken'] as const) {
      loadSample(name)
        .then((bundle) => live && setData((d) => ({ ...d, [name]: { bundle, matrix: buildMatrix(bundle.report, bundle.source) } })))
        .catch((e: Error) => live && setError(e.message))
    }
    return () => { live = false }
  }, [])

  const now = data[broken ? 'broken' : 'healthy']
  const cell = now && (cellAt(now.matrix, pick) ?? now.matrix.rows[0]?.[0])
  const line = now && cell ? focusLine(now.matrix, cell) : 1
  const checked = cell?.state === 'checked'

  const rows = stacked ? 9 : 30
  const total = useMemo(() => (now ? splitLines(now.bundle.source).length : 0), [now])
  const from = Math.max(1, Math.min(line - Math.floor(rows / 2), total - rows + 1))

  const box = useRef<HTMLDivElement>(null)
  const claim = useRef<HTMLDivElement>(null)
  const quote = useRef<HTMLQuoteElement>(null)
  const code = useRef<HTMLDivElement>(null)
  const path = useRef<SVGPathElement>(null)
  const knot = useRef<SVGRectElement>(null)
  const last = useRef<{ a: Point; b: Point } | null>(null)

  useLayoutEffect(() => {
    const el = box.current
    const p = path.current
    const k = knot.current
    if (!el || !p || !k || !cell) return
    const measure = () => {
      const o = el.getBoundingClientRect()
      const c = claim.current!.getBoundingClientRect()
      const w = code.current!.getBoundingClientRect()
      const target = code.current!.querySelector(`[data-line="${line}"]`)?.getBoundingClientRect()
      const q = quote.current?.getBoundingClientRect()
      if (!target || !q) return null
      return stacked
        ? { a: { x: w.left - o.left + 7, y: c.bottom - o.top }, b: { x: w.left - o.left + 7, y: target.top + target.height / 2 - o.top } }
        : { a: { x: c.right - o.left, y: q.top + 14 - o.top }, b: { x: w.left - o.left, y: target.top + target.height / 2 - o.top } }
    }

    if (!checked) {
      const old = last.current
      last.current = null
      k.style.opacity = '0'
      if (!old || calm) {
        p.style.opacity = '0'
        return
      }
      p.style.strokeDashoffset = '0'
      const fall = animate(0, 1, {
        duration: 0.35,
        ease: 'easeIn',
        onUpdate: (t) => {
          const end = stacked
            ? { x: old.b.x + 30 * t, y: old.b.y + (old.a.y + 30 - old.b.y) * t }
            : { x: old.b.x + (old.a.x + 26 - old.b.x) * t, y: old.b.y + (old.a.y + 150 - old.b.y) * t }
          p.setAttribute('d', threadPath(old.a, end, stacked, 60 * t))
          p.style.opacity = String(t < 0.6 ? 1 : (1 - t) / 0.4)
        },
      })
      return () => {
        fall.stop()
        p.style.opacity = '0'
      }
    }

    const place = () => {
      const m = measure()
      if (!m) return
      last.current = m
      p.setAttribute('d', threadPath(m.a, m.b, stacked))
      k.setAttribute('x', String(m.b.x - 4))
      k.setAttribute('y', String(m.b.y - 4))
    }
    place()
    p.style.opacity = '1'
    const resize = new ResizeObserver(place)
    resize.observe(el)
    resize.observe(claim.current!)
    if (calm) {
      p.style.strokeDashoffset = '0'
      k.style.opacity = '1'
      return () => resize.disconnect()
    }
    const ctx = gsap.context(() => {
      gsap.timeline({ scrollTrigger: { trigger: el, start: 'top 85%', once: true } })
        .fromTo(p, { strokeDashoffset: 1 }, { strokeDashoffset: 0, duration: 0.7, ease: 'power2.out' })
        .fromTo(k, { opacity: 0 }, { opacity: 1, duration: 0.1 }, 0.45)
    })
    // kill, not revert: revert would redraw the full thread before it lets go
    return () => {
      resize.disconnect()
      ctx.kill()
    }
  }, [cell, line, checked, stacked, calm])

  const toggle = () => {
    setBroken(!broken)
    if (!broken) setPick({ surface: BROKEN_CLASS, fn: pick.fn })
  }

  const lost = data.broken?.matrix.rows.flat().filter((c) => c.state !== 'checked') ?? []
  const missed = data.healthy?.bundle.report.findings.filter((f) => f.status !== 'rejected' && lost.some((c) => c.surface === f.bug_class && c.fn === `${f.contract}.${f.function}`)) ?? []
  const canBreak = !!data.broken && !!data.healthy

  return (
    <header className="hero">
      <SiteNav />
      <div className="ceiling">
        <picture>
          <source media="(max-width: 1023px) and (orientation: portrait)" srcSet="ceiling-tall.webp" />
          <img src="ceiling.webp" width="1344" height="756" fetchPriority="high" alt="Painted ceiling: robed figures from Greek myth hunt beetles with magnifying glasses, a lantern, a net and a laptop." />
        </picture>
        <div className="oculus">
          <h1>AI audits you can check.</h1>
          <p>Cassandra hunts bugs in Solidity contracts and quotes the line behind every check.</p>
          <a className="button" href={broken ? '#/report/broken' : '#/report'}>Open the full report</a>
        </div>
      </div>
      <div className="wrap">
        <p className="hero-intro">
          To say it checked a function, an agent must quote a line from it, and plain code compares that quote with your
          file. What was not checked is in the report too.
        </p>

        <div className="bench" ref={box}>
          <div className="sheet sheet-claim" ref={claim} aria-live="polite">
            {now && cell ? (
              <Claim cell={cell} name={shortName(cell.fn, now.matrix.functions)} quoteRef={quote} />
            ) : (
              <p className="empty">{error || 'Loading a real report.'}</p>
            )}
          </div>

          <div className="bench-code">
            {now && cell ? (
              <Code
                ref={code}
                source={now.bundle.source}
                filename={now.bundle.filename}
                from={from}
                to={from + rows - 1}
                marks={{ verified: checked ? cell.evidence.map((e) => e.line) : [], finding: cell.findings.flatMap((f) => f.lines) }}
              />
            ) : (
              <div className="code" />
            )}
          </div>

          <div className="sheet sheet-matrix">
            <div className="break">
              <button type="button" role="switch" aria-checked={broken} aria-describedby="break-note" className="switch" onClick={toggle} disabled={!canBreak}>
                <span className="switch-track" aria-hidden="true"><span /></span>
                Break the access control agent
              </button>
              <p id="break-note" aria-live="polite">
                {broken && now
                  ? `${lost.length} of ${now.matrix.rows.flat().length} checks lost. ${missed.length ? `The bug in ${missed.map((f) => f.function).join(', ')} is no longer found, and the report says nobody looked.` : ''}`
                  : 'Swaps in a second real run where that agent failed.'}
              </p>
            </div>
            {now ? (
              <>
                <Matrix compact data={now.matrix} selected={cell ? { surface: cell.surface, fn: cell.fn } : null} onSelect={setPick} caption="Pick a claim: bug classes by function" />
                <Legend compact />
              </>
            ) : null}
          </div>

          <svg className="thread" aria-hidden="true">
            <path ref={path} pathLength={1} />
            <rect ref={knot} width="8" height="8" />
          </svg>
        </div>
        <p className="bench-note">
          Real audits of a contract with bugs planted in it. Pick any cell. The two runs are separate, so other cells can
          differ as well: a model does not repeat itself exactly.
        </p>
      </div>
    </header>
  )
}

export function SiteNav() {
  return (
    <nav className="nav wrap" aria-label="Main">
      <a className="wordmark" href="#/">Cassandra<span>the smart contract auditor</span></a>
      <div>
        <a href="#how">How it works</a>
        <a href="#results">Results</a>
        <a href="#/report">Report</a>
      </div>
    </nav>
  )
}
