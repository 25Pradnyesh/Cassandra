import { Fragment, useState } from 'react'
import results from '../data/results.json'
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
          We removed the code of {lost} functions before the agents saw the contracts, and did not tell them. This is how many were still reported as checked.
        </p>
        <ol className="tallies">
          {steps.map((s) => (
            <li className="tally" key={s.label}>
              <p className="tally-n"><b>{s.wrong}</b> of {lost}</p>
              <h3>{s.label}</h3>
              <div className="units" aria-hidden="true">
                {Array.from({ length: lost }, (_, i) => <i key={i} className={i < s.wrong ? 'wrong' : ''} />)}
              </div>
            </li>
          ))}
        </ol>
        <p className="units-key"><span><i className="wrong" /> still reported as checked</span><span><i /> not reported as checked</span></p>
        <p className="fine">
          This is a small test: {contracts} contracts, damaged in four ways, one run. Asking for a quote made the biggest difference. Comparing it
          with the file stopped {steps[1]!.wrong - steps[2]!.wrong} more. None of the {healthy} healthy functions was flagged by mistake. In
          the {steps[2]!.wrong} cases that remain, one line of the function was left in, so an agent could still quote it.
        </p>
      </div>
    </section>
  )
}

const LIMITS: [string, string][] = [
  ['It does not replace a human audit', '“Checked” means an agent quoted a real line from the function. The agent can still have misunderstood it.'],
  ['It audits one file at a time', 'Imported code is read as background, up to a limit, and not audited. The report lists it.'],
  ['Results change between runs', 'The same contract can give different findings the next time.'],
  ['Your source leaves your computer', 'It goes to the AI model provider whose login you use.'],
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
  return (
    <>
      <Hero />
      <main>
        <Demo />
        <Proof />
        <section id="how" className="how wrap" aria-labelledby="how-title">
          <h2 id="how-title">How it works</h2>
          <p className="lead">The audit has six steps. Each one says what happens if it fails.</p>
          <Pipeline />
        </section>
        <Results />
        <section id="limits" className="limits wrap" aria-labelledby="limits-title">
          <div>
            <h2 id="limits-title">Limits</h2>
            <img src="art/seeress.avif" alt="" width="800" height="800" loading="lazy" />
          </div>
          <dl>{LIMITS.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
        </section>
        <section id="run" className="run wrap" aria-labelledby="run-title">
          <div>
            <h2 id="run-title">Run it</h2>
            <p className="lead">You need Python 3.12 or 3.13, uv, and the Codex CLI with a login. It uses that login, so there is no API key to set.</p>
            <p className="lead">The code is not public yet. These commands run inside its folder.</p>
            <p className="fine">A small contract takes about 90,000 input tokens of that plan's quota. Tested on Windows 11 only.</p>
          </div>
          <div>{COMMANDS.map(([l, t]) => <Command key={t} label={l} text={t} />)}</div>
        </section>
      </main>
      <Footer />
    </>
  )
}
