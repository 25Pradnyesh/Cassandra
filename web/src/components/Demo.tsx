import gsap from 'gsap'
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { loadSample, type Sample } from '../lib/load.ts'
import { buildMatrix, type Cell, isNote, isRejected, type Matrix as MatrixData, shortName, splitLines } from '../lib/matrix.ts'
import { reducedMotion, showAnswer, useMedia } from '../lib/media.ts'
import type { Bundle } from '../lib/types.ts'
import { Claim } from './Claim.tsx'
import { Code } from './Code.tsx'
import { describe, Legend, Matrix, type Pick } from './Matrix.tsx'

type Point = { x: number; y: number }
type Loaded = { bundle: Bundle; matrix: MatrixData }

const BROKEN_CLASS = 'access_control'
const START: Pick = { surface: BROKEN_CLASS, fn: 'Treasury.setOwner' }
const THREAD_INSET = 7

/** The thread leaves the quote, runs straight to `edge`, then drops to the line. */
const threadPath = (a: Point, b: Point, edge: number, stacked: boolean, sag = 0) => {
  if (stacked) {
    const bend = Math.min(10, Math.max(0, edge - a.x))
    return `M${a.x} ${a.y}H${edge - bend}Q${edge} ${a.y} ${edge} ${a.y + bend}V${b.y}`
  }
  const mid = (edge + b.x) / 2
  return `M${a.x} ${a.y}H${edge}C${mid} ${a.y + sag} ${mid} ${b.y + sag} ${b.x} ${b.y}`
}

const cellAt = (matrix: MatrixData, p: Pick): Cell | undefined =>
  matrix.rows[matrix.surfaces.indexOf(p.surface)]?.[matrix.functions.indexOf(p.fn)]

/** The line to centre: the quote, or for an unproven cell any proven line of the same function. */
const focusLine = (matrix: MatrixData, cell: Cell) =>
  [cell, ...matrix.rows.map((r) => r[matrix.functions.indexOf(cell.fn)]!)].find((c) => c.state === 'checked')?.evidence[0]?.line ?? 1

export function Demo() {
  const [data, setData] = useState<Partial<Record<Sample, Loaded>>>({})
  const [error, setError] = useState('')
  const [broken, setBroken] = useState(false)
  const [pick, setPick] = useState(START)
  const [said, setSaid] = useState('')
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

  const rows = stacked ? 7 : 29
  const total = useMemo(() => (now ? splitLines(now.bundle.source).length : 0), [now])
  const from = Math.max(1, Math.min(line - Math.floor(rows / 2), total - rows + 1))

  const box = useRef<HTMLDivElement>(null)
  const ledger = useRef<HTMLDivElement>(null)
  const claim = useRef<HTMLDivElement>(null)
  const quote = useRef<HTMLQuoteElement>(null)
  const code = useRef<HTMLDivElement>(null)
  const path = useRef<SVGPathElement>(null)
  const cellPath = useRef<SVGPathElement>(null)
  const knot = useRef<SVGRectElement>(null)
  const last = useRef<{ a: Point; b: Point; edge: number } | null>(null)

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
      const q = quote.current?.querySelector('mark')?.getClientRects()[0]
      if (!target || !q) return null
      const edge = c.right - o.left - (stacked ? THREAD_INSET : 0)
      return {
        edge,
        a: { x: q.right - o.left, y: q.top + q.height / 2 - o.top },
        b: { x: stacked ? edge : w.left - o.left, y: target.top + target.height / 2 - o.top },
      }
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
      const state = { t: 0 }
      const fall = gsap.to(state, {
        t: 1,
        duration: 0.35,
        ease: 'power1.in',
        onUpdate: () => {
          const { t } = state
          const end = stacked
            ? { x: old.b.x, y: old.b.y + (old.a.y + 30 - old.b.y) * t }
            : { x: old.b.x + (old.edge + 26 - old.b.x) * t, y: old.b.y + (old.a.y + 150 - old.b.y) * t }
          p.setAttribute('d', threadPath(old.a, end, old.edge, stacked, 60 * t))
          p.style.opacity = String(t < 0.6 ? 1 : (1 - t) / 0.4)
        },
      })
      return () => {
        fall.kill()
        p.style.opacity = '0'
      }
    }

    const place = () => {
      const m = measure()
      if (!m) return
      last.current = m
      p.setAttribute('d', threadPath(m.a, m.b, m.edge, stacked))
      k.setAttribute('x', String(m.b.x - 4))
      k.setAttribute('y', String(m.b.y - 4))
    }
    place()
    p.style.opacity = '1'
    const resize = new ResizeObserver(place)
    resize.observe(el)
    resize.observe(claim.current!)
    if (stacked) resize.observe(code.current!)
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

  useLayoutEffect(() => {
    const link = cellPath.current
    const el = box.current
    const panel = claim.current
    const scroll = ledger.current?.querySelector('.matrix-scroll')
    const button = scroll?.querySelector('[aria-selected="true"] .cell')
    const label = button?.closest('tr')?.querySelector('th')
    if (!stacked || !checked || !link || !el || !panel || !scroll || !button || !label) return

    const place = () => {
      const frame = el.getBoundingClientRect()
      const viewport = scroll.getBoundingClientRect()
      const picked = button.getBoundingClientRect()
      const q = quote.current?.querySelector('mark')?.getClientRects()[0]
      const left = label.getBoundingClientRect().right
      const right = viewport.left + scroll.clientWidth
      if (!q || picked.right <= left + 1 || picked.left >= right - 1) {
        link.removeAttribute('d')
        return
      }
      const x = Math.min(picked.right, right - 1) - frame.left
      const edge = panel.getBoundingClientRect().right - frame.left - THREAD_INSET
      const join = q.top + q.height / 2 - frame.top
      link.setAttribute('d', `M${x} ${picked.bottom - frame.top}V${viewport.bottom - frame.top + 2}H${edge}V${join}H${q.right - frame.left}`)
    }
    place()
    const resize = new ResizeObserver(place)
    resize.observe(scroll)
    resize.observe(button)
    resize.observe(panel)
    scroll.addEventListener('scroll', place, { passive: true })
    return () => {
      scroll.removeEventListener('scroll', place)
      resize.disconnect()
      link.removeAttribute('d')
    }
  }, [cell, checked, stacked])

  const toggle = () => {
    setBroken(!broken)
    if (!broken) setPick({ surface: BROKEN_CLASS, fn: pick.fn })
  }

  const select = (p: Pick) => {
    setPick(p)
    setSaid(describe(cellAt(now!.matrix, p)!, shortName(p.fn, now!.matrix.functions)))
    if (stacked) showAnswer(claim.current)
  }

  const lost = data.broken?.matrix.rows.flat().filter((c) => c.state !== 'checked') ?? []
  const missed = data.healthy?.bundle.report.findings.filter((f) => !isRejected(f) && !isNote(f) && lost.some((c) => c.surface === f.bug_class && c.fn === `${f.contract}.${f.function}`)) ?? []
  const canBreak = !!data.broken && !!data.healthy

  return (
    <section id="demo" className="demo" aria-labelledby="demo-title">
      <div className="wrap">
        <div className="demo-head">
          <h2 id="demo-title">See the proof</h2>
          <p>
            Cassandra uses AI agents to look for bugs in Solidity smart contracts. To say it checked a function, an agent must
            quote every line in it that changes stored data or calls another contract. Ordinary code then compares each quote with your file. The report also lists what was not checked.
          </p>
          <img src="art/demo.avif" alt="" loading="lazy" />
        </div>

        <div className="bench" ref={box}>
          <div className="sheet sheet-matrix" ref={ledger}>
            <div className="break">
              <button type="button" role="switch" aria-checked={broken} aria-describedby="break-note" className="switch" onClick={toggle} disabled={!canBreak}>
                <span className="switch-track" aria-hidden="true"><span /></span>
                Break the access control agent
              </button>
              <p id="break-note" aria-live="polite">
                {broken && now
                  ? `${lost.length} of ${now.matrix.rows.flat().length} checks lost. ${missed.length ? `The bug in ${missed.map((f) => f.function).join(', ')} is no longer found, and the report marks that check as not done.` : ''}`
                  : 'Shows a second real run, where we made that agent fail on purpose.'}
              </p>
            </div>
            {now ? (
              <>
                <Matrix compact data={now.matrix} selected={cell ? { surface: cell.surface, fn: cell.fn } : null} onSelect={select} caption="Pick a claim: bug classes by function" />
                <Legend compact />
                <p className="visually-hidden" role="status">{said}</p>
              </>
            ) : null}
          </div>

          <div className="sheet sheet-claim" ref={claim}>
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
                marks={{ verified: checked ? cell.evidence.map((e) => e.line) : [], finding: cell.findings.filter((f) => !isNote(f)).flatMap((f) => f.lines) }}
              />
            ) : (
              <div className="code" />
            )}
          </div>

          <svg className="thread" aria-hidden="true">
            <path ref={cellPath} className="thread-cell" />
            <path ref={path} pathLength={1} />
            <rect ref={knot} width="8" height="8" />
          </svg>
        </div>
        <p className="bench-note">
          Real audits of a contract with bugs planted in it. Pick any cell. The two runs are separate, so other cells can
          differ as well: a model does not repeat itself exactly.
        </p>
        <a className="button" href={broken ? '#/report/broken' : '#/report'}>Read this full report</a>
      </div>
    </section>
  )
}
