import gsap from 'gsap'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { reducedMotion, useMedia } from '../lib/media.ts'

const AGENTS = ['Reentrancy', 'Access control', 'Arithmetic', 'Calls and denial of service', 'Prices, order, randomness and time', 'Money logic']

const STEPS = [
  {
    name: 'Slither',
    text: 'A free static analyser reads the contract first. Its alerts go to the agents as hints, not as facts.',
    fails: 'The report lists Slither as a gap. The audit goes on without hints.',
  },
  {
    name: 'Planner',
    text: 'Tells each agent which functions to look at first. Every agent still gets every function.',
    fails: 'Each agent does a full scan, and the report shows the error.',
  },
  {
    name: 'Six agents',
    text: 'Each looks for its own kinds of bug. They work at the same time.',
    fails: 'It gets one more try. Then its bug classes are marked not checked for every function.',
  },
  {
    name: 'Quote check',
    text: 'For each function an agent says it checked, it must quote a line from inside it. Ordinary code, not a model, compares the quote with the file.',
    fails: 'The report marks that check as not proven.',
  },
  {
    name: 'Judge',
    text: 'Tries to refute every finding. It can reject a finding or mark it as a duplicate, with a reason. It cannot delete one.',
    fails: 'The findings stay, marked as not reviewed.',
  },
  {
    name: 'Report',
    text: 'Findings, a grid of what was checked, and the gaps. A finding is called confirmed only if an exploit test for it ran and passed.',
    fails: 'Whatever is missing is listed as a gap, so an unfinished report does not look clean.',
  },
]

type Box = { left: number; right: number; top: number; bottom: number }
type Edge = { d: string; ends: [number, number][] }

const GAP = 8

/**
 * The lines from picture `a` to picture `b`. They fan out into the six agents and come back together after them.
 * `width` is the width of the list and `spare` the free space to its right, where a line turns to reach the next row.
 */
function join(a: Box, b: Box, from: number, width: number, spare: number): Edge[] {
  const nextRow = b.top >= a.bottom && b.right <= a.left
  const many = from === 2 || (from === 1 && !nextRow)
  const offsets = many ? AGENTS.map((_, i) => i - (AGENTS.length - 1) / 2) : [0]
  const y = (a.top + a.bottom) / 2
  const cx = (b.left + b.right) / 2
  return offsets.map((o) => {
    // Six lines leave the agents spread out and arrive at them spread out. The other end is one point.
    const start = from === 2 ? o : 0
    const end = from === 1 ? o : 0
    if (!nextRow && b.top < a.bottom) {
      const [x1, x2, y1, y2, mid] = [a.right + GAP, b.left - GAP, y + start * 18, y + end * 18, (a.right + b.left) / 2]
      return { d: `M${x1} ${y1}C${mid} ${y1} ${mid} ${y2} ${x2} ${y2}`, ends: [[x1, y1], [x2, y2]] }
    }
    if (!nextRow) {
      const [x1, x2, y1, y2] = [cx + start * 11, cx + end * 11, a.bottom + GAP, b.top - GAP]
      const mid = (y1 + y2) / 2
      return { d: `M${x1} ${y1}C${x1} ${mid} ${x2} ${mid} ${x2} ${y2}`, ends: [[x1, y1], [x2, y2]] }
    }
    const [x1, y1, y2] = [a.right + GAP, y + start * 18, b.top - GAP]
    const [right, turn, r] = [width + spare, b.top - 26, 12]
    return {
      d: `M${x1} ${y1}C${x1 + 36} ${y1} ${x1 + 36} ${y} ${x1 + 72} ${y}H${right - r}Q${right} ${y} ${right} ${y + r}V${turn - r}Q${right} ${turn} ${right - r} ${turn}H${cx + r}Q${cx} ${turn} ${cx} ${turn + r}V${y2}`,
      ends: [[x1, y1], [cx, y2]],
    }
  })
}

export function Pipeline() {
  const list = useRef<HTMLOListElement>(null)
  const [edges, setEdges] = useState<Edge[][]>([])
  const calm = useMedia(reducedMotion)

  useLayoutEffect(() => {
    const el = list.current!
    const place = () => {
      const o = el.getBoundingClientRect()
      const boxes = [...el.querySelectorAll('.plate > img')].map((img) => {
        const r = img.getBoundingClientRect()
        return { left: r.left - o.left, right: r.right - o.left, top: r.top - o.top, bottom: r.bottom - o.top }
      })
      const spare = Math.min(28, parseFloat(getComputedStyle(el.parentElement!).paddingRight) - 14)
      setEdges(boxes.slice(1).map((b, i) => join(boxes[i]!, b, i, o.width, spare)))
    }
    const resize = new ResizeObserver(place)
    resize.observe(el)
    return () => resize.disconnect()
  }, [])

  // The lines are always there in full. They only fill with ink on scroll.
  const drawn = edges.length > 0
  useEffect(() => {
    if (calm || !drawn) return
    const ctx = gsap.context(() => {
      const ink = gsap.timeline({ scrollTrigger: { trigger: list.current, start: 'top 70%', end: 'bottom 85%', scrub: true } })
      STEPS.slice(1).forEach((_, i) => ink.fromTo(`.edge-${i} .lit`, { strokeDashoffset: 1 }, { strokeDashoffset: 0, ease: 'none', duration: 1 }))
    }, list)
    return () => ctx.revert()
  }, [calm, drawn])

  return (
    <ol className="plates" ref={list}>
      {STEPS.map((s, i) => (
        <li key={s.name} className="plate">
          <img src={`art/step${i + 1}.avif`} alt="" width="800" height="800" loading="lazy" />
          <div className="plate-text">
            <h3><span>{i + 1}</span> {s.name}</h3>
            <p>{s.text}</p>
            {i === 2 && <p className="agents">{AGENTS.join('; ')}.</p>}
            <p className="fails"><b>If it fails</b> {s.fails}</p>
          </div>
          {/* Inside an item, because a list may only hold items. It is placed against the list. */}
          {i === 0 && (
            <svg className="edges" aria-hidden="true">
              {edges.map((lines, n) => (
                <g key={n} className={`edge-${n}`}>
                  {lines.map((e, k) => <path key={k} d={e.d} />)}
                  {lines.map((e, k) => <path key={k} className="lit" d={e.d} pathLength={1} />)}
                  {lines.flatMap((e) => e.ends).map(([x, y], k) => <rect key={k} x={x - 3} y={y - 3} width="6" height="6" />)}
                </g>
              ))}
            </svg>
          )}
        </li>
      ))}
    </ol>
  )
}
