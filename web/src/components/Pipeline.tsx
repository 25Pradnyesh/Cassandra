import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { useEffect, useRef, type CSSProperties } from 'react'
import { reducedMotion, useMedia } from '../lib/media.ts'

const AGENTS = ['Reentrancy', 'Access control', 'Arithmetic', 'Calls and denial of service', 'Prices, order, randomness and time', 'Money logic']
const STRANDS = AGENTS.map((_, i) => 5 + i * 18)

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
    text: 'For each function an agent says it checked, it must quote every state write (a line that changes stored data) and external call that Slither lists. If there are none, it quotes the returns, and if there are none either, every require and if. It also quotes every state variable. Ordinary code, not a model, compares the quotes with the file.',
    fails: 'If a line is missing, the report marks that check as not proven. If Slither cannot list the lines, one quote is enough and the report says so.',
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

// Real size of each picture, so that a phone can show it without empty bands above and below.
const PICTURES: [number, number][] = [[684, 655], [815, 476], [911, 561], [700, 544], [590, 653], [735, 596]]

const curve = (from: number, to: number) => `M${from} 0C${from} 60 ${to} 40 ${to} 100`

/** The line from one plate to the next. It is drawn in full and only fills with ink on scroll. */
function Strand({ paths }: { paths: string[] }) {
  return (
    <div className="strand" aria-hidden="true">
      {['base', 'lit'].map((k) => (
        <svg key={k} className={k} viewBox="0 0 100 100" preserveAspectRatio="none">
          {paths.map((d, i) => <path key={i} d={d} />)}
        </svg>
      ))}
    </div>
  )
}

export function Pipeline() {
  const list = useRef<HTMLOListElement>(null)
  const calm = useMedia(reducedMotion)
  const stacked = useMedia('(max-width: 860px)')

  useEffect(() => {
    if (calm) return
    const ctx = gsap.context(() => {
      for (const el of gsap.utils.toArray<HTMLElement>('.strand')) {
        gsap.fromTo(el, { '--p': 0 }, { '--p': 1, ease: 'none', scrollTrigger: { trigger: el, start: 'top 75%', end: 'bottom 55%', scrub: true } })
      }
    }, list)
    void document.fonts.ready.then(() => ScrollTrigger.refresh())
    return () => ctx.revert()
  }, [calm, stacked])

  // Where each line starts and ends, in percent of the width: the middle of the plates it joins.
  const at = (x: number) => (stacked ? 50 : x)
  const into: Record<number, string[]> = {
    1: [curve(at(20), at(80))],
    2: STRANDS.map((x) => curve(at(80), x)),
    3: STRANDS.map((x) => curve(x, at(24))),
    4: [stacked ? curve(50, 50) : 'M0 0C70 0 100 30 100 100'],
    5: [curve(at(76), 50)],
  }

  return (
    <ol className="plates" ref={list}>
      {STEPS.map((s, i) => (
        <li key={s.name} className={`plate plate-${i + 1}`}>
          {into[i] && <Strand paths={into[i]} />}
          <img src={`art/step${i + 1}.avif`} alt="" width={PICTURES[i]![0]} height={PICTURES[i]![1]} style={{ '--ratio': PICTURES[i]![0] / PICTURES[i]![1] } as CSSProperties} loading="lazy" />
          {i === 2 && <ul className="agents" aria-label="The six agents">{AGENTS.map((a) => <li key={a}>{a}</li>)}</ul>}
          <div className="plate-text">
            <h3>{s.name}</h3>
            <p>{s.text}</p>
            <p className="fails"><b>If it fails</b> {s.fails}</p>
          </div>
        </li>
      ))}
    </ol>
  )
}
