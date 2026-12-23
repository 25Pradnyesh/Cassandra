import gsap from 'gsap'
import { Fragment, useEffect, useRef, useState } from 'react'
import results from '../data/results.json'
import { reducedMotion, useMedia } from '../lib/media.ts'
import { Demo } from './Demo.tsx'
import { Footer } from './Footer.tsx'
import { Hero } from './Hero.tsx'
import { Pipeline } from './Pipeline.tsx'
import { Results } from './Results.tsx'

function Proof() {
  const { lost, steps, healthy, contracts } = results.proof
  return (
    <section className="proof" aria-labelledby="proof-title">
      <div className="wrap">
        <h2 id="proof-title">Why “checked” needs proof</h2>
        <p className="lead">
          We removed code from contracts before the agents saw them, without saying so. In total {lost} functions lost their code. Then we looked at which ones were still reported as checked.
        </p>
        <ol className="tallies">
          {steps.map((s) => (
            <li className="tally" key={s.label}>
              <p className="tally-n"><b>{s.wrong}</b> of {lost}</p>
              <div>
                <h3>{s.label}</h3>
                <p>{s.wrong} damaged functions still reported as checked</p>
              </div>
              <div className="units" aria-hidden="true">
                {Array.from({ length: lost }, (_, i) => <i key={i} className={i < s.wrong ? 'wrong' : ''} />)}
              </div>
            </li>
          ))}
        </ol>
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
      <h3>{label}</h3>
      <button type="button" onClick={copy} aria-label={`Copy command: ${label}`}><span aria-live="polite">{said || 'Copy'}</span></button>
      <code>
        {text.split('\n').map((line) => (
          <span key={line} className="command-line">{line.split(' ').map((word, i) => <Fragment key={i}>{i > 0 && ' '}<span>{word}</span></Fragment>)}</span>
        ))}
      </code>
    </div>
  )
}

export function Landing() {
  const main = useRef<HTMLElement>(null)
  const calm = useMedia(reducedMotion)

  // Only pictures fade in. Text is never hidden, so a missed trigger cannot lose a word.
  useEffect(() => {
    if (calm) return
    const ctx = gsap.context(() => {
      for (const el of gsap.utils.toArray<HTMLElement>('.reveal')) {
        gsap.from(el, { opacity: 0, y: 28, duration: 0.9, ease: 'power2.out', scrollTrigger: { trigger: el, start: 'top 88%', once: true } })
      }
    }, main)
    return () => ctx.revert()
  }, [calm])

  return (
    <>
      <Hero />
      <main ref={main}>
        <Demo />
        <section id="how" className="how wrap" aria-labelledby="how-title">
          <h2 id="how-title">How it works</h2>
          <p className="lead">Six steps, and each one has an answer for the day it fails.</p>
          <Pipeline />
        </section>
        <Proof />
        <Results />
        <section id="limits" className="limits wrap" aria-labelledby="limits-title">
          <div>
            <h2 id="limits-title">What it does not do</h2>
            <img className="reveal" src="art/seeress.avif" alt="" width="800" height="800" loading="lazy" />
          </div>
          <dl>{LIMITS.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
        </section>
        <section id="run" className="run wrap" aria-labelledby="run-title">
          <div>
            <h2 id="run-title">Run it</h2>
            <p className="lead">You need Python 3.12 or 3.13, uv, and the Codex CLI with a login. It uses that login, so there is no API key to set.</p>
            <p className="fine">A small contract takes about 90,000 input tokens of that plan's quota. Tested on Windows 11 only.</p>
          </div>
          <div>{COMMANDS.map(([l, t]) => <Command key={t} label={l} text={t} />)}</div>
        </section>
      </main>
      <Footer />
    </>
  )
}
