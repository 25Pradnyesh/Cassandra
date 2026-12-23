import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { useEffect, useRef, useState } from 'react'
import results from '../data/results.json'
import { reducedMotion, useMedia } from '../lib/media.ts'
import { Hero } from './Hero.tsx'

const STRANDS = [10, 30, 50, 70, 90]
const STEPS = [
  {
    name: 'Slither',
    rail: ['M50 0V100'],
    text: 'A free static analyser reads the contract first. Its alerts go to the agents as hints, not as facts.',
    fails: 'The report lists Slither as a gap. The audit goes on without hints.',
  },
  {
    name: 'Planner',
    rail: STRANDS.map((x) => `M50 0V35C50 70 ${x} 65 ${x} 100`),
    text: 'Tells each agent which functions to look at first. Every agent still gets every function.',
    fails: 'Each agent does a full scan, and the report shows the error.',
  },
  {
    name: 'Five agents',
    rail: STRANDS.map((x) => `M${x} 0V100`),
    text: 'Each looks for its own kinds of bug: reentrancy, access control, arithmetic, calls and denial of service, and manipulation. They work at the same time.',
    fails: 'It gets one more try. Then its bug classes are marked not checked for every function.',
  },
  {
    name: 'Quote check',
    rail: STRANDS.map((x) => `M${x} 0C${x} 45 50 35 50 70V100`),
    text: 'For each function an agent says it checked, it must quote a line from inside it. Ordinary code, not a model, compares the quote with the file.',
    fails: 'The cell says not proven.',
  },
  {
    name: 'Judge',
    rail: ['M50 0V100'],
    text: 'Tries to refute every finding. It can reject a finding or mark it as a duplicate, with a reason. It cannot delete one.',
    fails: 'The findings stay, marked as not reviewed.',
  },
  {
    name: 'Report',
    rail: ['M50 0V46'],
    text: 'Findings, a grid of what was checked, and the gaps. A finding is called confirmed only if an exploit test for it ran and passed.',
    fails: 'Anything lost on the way is listed as a gap, so an unfinished report does not look clean.',
  },
]

function Pipeline() {
  const list = useRef<HTMLOListElement>(null)
  const calm = useMedia(reducedMotion)
  useEffect(() => {
    if (calm) return
    const ctx = gsap.context(() => {
      for (const li of list.current!.children) {
        ScrollTrigger.create({
          trigger: li,
          start: 'top 62%',
          end: 'bottom 62%',
          onUpdate: (s) => (li as HTMLElement).style.setProperty('--p', String(s.progress)),
          onRefresh: (s) => (li as HTMLElement).style.setProperty('--p', String(s.progress)),
          onToggle: (s) => li.classList.toggle('now', s.isActive),
        })
      }
    })
    void document.fonts.ready.then(() => ScrollTrigger.refresh())
    return () => ctx.revert()
  }, [calm])
  return (
    <ol className="steps" ref={list}>
      {STEPS.map((s, i) => (
        <li key={s.name}>
          <div className="rail" aria-hidden="true">
            {['base', 'lit'].map((k) => (
              <svg key={k} className={k} viewBox="0 0 100 100" preserveAspectRatio="none">
                {s.rail.map((d) => <path key={d} d={d} />)}
              </svg>
            ))}
            {i === STEPS.length - 1 && <span className="rail-end" />}
          </div>
          <h3>{s.name}</h3>
          <p>{s.text}</p>
          <p className="fails"><b>If it fails</b> {s.fails}</p>
        </li>
      ))}
    </ol>
  )
}

function Proof() {
  const { lost, steps, healthy, contracts } = results.proof
  return (
    <section className="proof" aria-labelledby="proof-title">
      <div className="wrap">
        <h2 id="proof-title">Why “checked” needs proof</h2>
        <p className="lead">
          We removed code from contracts before the agents saw them, without saying so. In total {lost} functions lost their code. Then we looked at which ones were still reported as checked.
        </p>
        <div className="tallies">
          {steps.map((s) => (
            <div className="tally" key={s.label}>
              <h3>{s.label}</h3>
              <p className="tally-n"><b>{s.wrong}</b> of {lost} <span>damaged functions still reported as checked</span></p>
              <div className="units" aria-hidden="true">
                {Array.from({ length: lost }, (_, i) => <i key={i} className={i < s.wrong ? 'wrong' : ''} />)}
              </div>
            </div>
          ))}
        </div>
        <p className="units-key" aria-hidden="true"><span><i className="wrong" /> wrongly reported as checked</span><span><i /> admitted as not checked</span></p>
        <p className="fine">
          This is a small test: {contracts} contracts damaged in four ways, one run. Asking for quotes did most of the work. The check in code
          stopped {steps[1]!.wrong - steps[2]!.wrong} more. None of the {healthy} healthy functions was flagged by mistake. All {steps[2]!.wrong} misses
          left are functions where one line survived: an agent can quote that line and still pass.
        </p>
      </div>
    </section>
  )
}

type Score = { found: number; labels: number; recall: number; ci95: number[]; cleanFlagged: number; clean: number; errors: number }
const percent = (n: number) => `${Math.round(n * 100)}%`

function Results() {
  const { auditors, splits } = results.detection
  return (
    <section id="results" className="results wrap" aria-labelledby="results-title">
      <h2 id="results-title">Bug-finding results</h2>
      <p className="lead">
        Share of known bugs found with the right class, on SmartBugs Curated contracts and on new ones written for this project. The bar is the 95%
        confidence interval: the smaller the sample, the wider the bar.
      </p>
      {(['dev', 'fresh', 'test'] as const).map((split) => (
        <div key={split} className="split" role="group" aria-label={splits[split]}>
          <h3>{splits[split]}</h3>
          {auditors.map((a) => {
            const s = (a.splits as Partial<Record<string, Score>>)[split]
            if (!s && a.name === 'Both together') return null
            return (
              <div className="score" key={a.name}>
                <p className="score-name">{a.name}</p>
                {s ? (
                  <>
                    <div className="axis" aria-hidden="true">
                      <span className="ci" style={{ left: percent(s.ci95[0]!), right: percent(1 - s.ci95[1]!) }} />
                      <span className="dot" style={{ left: percent(s.recall) }} />
                    </div>
                    <p className="score-text">
                      <b>{s.found} of {s.labels}</b> ({percent(s.recall)}, 95% CI {percent(s.ci95[0]!)} to {percent(s.ci95[1]!)}).
                      {' '}Flagged {s.cleanFlagged} of {s.clean} clean contracts.
                      {s.errors > 0 && ` ${s.errors} contracts ended in an error.`}
                    </p>
                  </>
                ) : (
                  <>
                    <div className="axis none" aria-hidden="true" />
                    <p className="score-text"><b>Not measured yet</b></p>
                  </>
                )}
              </div>
            )
          })}
        </div>
      ))}
      <div className="score-axis" aria-hidden="true"><span>0%</span><span>50%</span><span>100%</span></div>
      <p className="fine">
        These sets are small and the bars overlap, so this does not show that one tool is better. Cassandra also reads Slither's
        alerts as hints, and still missed bugs that Slither reported. The known contracts are famous, so a model may remember them.
        The new ones were written by an AI model and each has one planted bug, so they are easier than real code. One run per contract.
      </p>
    </section>
  )
}

const LIMITS: [string, string][] = [
  ['It does not replace a human audit.', '“Checked” means an agent had the code and quoted it. The agent can still be wrong about it.'],
  ['It reads one file.', 'Imported files are listed as not read. It does not reason across contracts or proxies.'],
  ['A quote can mislead.', 'It proves the agent had that line, not that it understood the function.'],
  ['Runs differ.', 'The same contract can give different findings the next time.'],
  ['Your source leaves your machine.', 'It goes to the AI model provider behind your Codex login.'],
]

const COMMANDS: [string, string][] = [
  ['Set up once', 'uv sync --all-extras\nuv run solc-select install 0.8.28\nuv run python scripts/fetch_rag.py'],
  ['Audit one file', 'uv run python -m cassandra_audit.agents examples/Treasury.sol'],
  ['Get JSON you can open in the report page', 'uv run python -m cassandra_audit.agents examples/Treasury.sol --json'],
  ['Make the access control agent fail', 'uv run python -m cassandra_audit.agents examples/Treasury.sol --break access_control=9'],
  ['Use this page with your own contracts', 'cd web && npm install && npm run build && cd ..\nuv run python -m cassandra_audit.server'],
]

function Command({ label, text }: { label: string; text: string }) {
  const [said, setSaid] = useState('')
  const copy = () =>
    navigator.clipboard.writeText(text).then(() => setSaid('Copied'), () => setSaid('Copy failed')).then(() => setTimeout(() => setSaid(''), 2000))
  return (
    <div className="command">
      <p>{label}</p>
      <div>
        <code tabIndex={0}>{text}</code>
        <button type="button" onClick={copy} aria-label={`Copy command: ${label}`}><span aria-live="polite">{said || 'Copy'}</span></button>
      </div>
    </div>
  )
}

export function Landing() {
  return (
    <>
      <Hero />
      <main>
        <section id="how" className="how wrap" aria-labelledby="how-title">
          <h2 id="how-title">How it works</h2>
          <p className="lead">Six steps, and each one has an answer for the day it fails.</p>
          <Pipeline />
        </section>
        <Proof />
        <Results />
        <section className="limits wrap" aria-labelledby="limits-title">
          <h2 id="limits-title">What it does not do</h2>
          <dl>{LIMITS.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
        </section>
        <section className="run" aria-labelledby="run-title">
          <div className="wrap">
            <div>
              <h2 id="run-title">Run it</h2>
              <p className="lead">You need Python 3.12 or 3.13, uv, and the Codex CLI with a login. It uses that login, so there is no API key to set.</p>
            </div>
            <div>{COMMANDS.map(([l, t]) => <Command key={t} label={l} text={t} />)}</div>
          </div>
        </section>
      </main>
      <Footer />
    </>
  )
}

export function Footer() {
  return (
    <footer className="footer">
      <div className="wrap">
        <p>Cassandra, the smart contract auditor</p>
        <p>Not related to Apache Cassandra, the database.</p>
      </div>
    </footer>
  )
}
