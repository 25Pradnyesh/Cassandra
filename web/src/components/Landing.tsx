import { Fragment, useState } from 'react'
import results from '../data/results.json'
import { Demo } from './Demo.tsx'
import { Footer } from './Footer.tsx'
import { Hero } from './Hero.tsx'
import { Pipeline } from './Pipeline.tsx'
import { Results } from './Results.tsx'

function Proof() {
  const { lost, steps, contracts, others } = results.proof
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
          This was a small test with {contracts} contracts damaged in four ways and one run per rule. Comparing the quote with the file
          stopped {steps[1]!.wrong - steps[2]!.wrong} more. In the {steps[2]!.wrong} remaining cases, one line of the function was left in, so an agent could still quote it.
          Asking for every state write and external call, or the return lines if there are none, brought the count to {steps[3]!.wrong}, but we wrote that rule after seeing those {steps[2]!.wrong} cases.
          On {others.contracts} other contracts, the new rule brought the count from {others.one} of {others.lost} to {others.all} of {others.lost}.
        </p>
      </div>
    </section>
  )
}

const LIMITS: [string, string][] = [
  ['It does not replace a human audit', '“Checked” means the agent quoted the lines the rule requires. It can still have misunderstood them.'],
  ['It audits one file at a time', 'Imported code is read as background, up to a limit, and not audited. The report lists it.'],
  ['Results change between runs', 'The same contract can give different findings the next time.'],
  ['Your source leaves your computer', 'It goes to the AI model provider whose login you use.'],
]

const COMMANDS: [string, string][] = [
  ['Set up once', 'uv run cassandra setup'],
  ['Audit one file', 'uv run cassandra audit examples/Treasury.sol'],
  ['Get JSON you can open in the report page', 'uv run cassandra audit examples/Treasury.sol --json'],
  ['Make the access control agent fail', 'uv run cassandra audit examples/Treasury.sol --break access_control=9'],
  ['Use this page with your own contracts', 'uv run cassandra serve'],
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
            <img src="art/seeress.avif" alt="" width="501" height="563" loading="lazy" />
          </div>
          <dl>{LIMITS.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
        </section>
        <section id="run" className="run wrap" aria-labelledby="run-title">
          <div>
            <h2 id="run-title">Run it</h2>
            <p className="lead">You need Python 3.12 or 3.13, uv, and the Codex CLI with a login. It uses that login, so there is no API key to set. An OpenAI-style API works too.</p>
            <p className="lead">Get the <a href="https://github.com/25Pradnyesh/Cassandra">code from GitHub</a>. These commands run inside its folder.</p>
            <p className="fine">A small contract takes about 35,000 input tokens of that plan's quota, 90,000 in version 1.1.0. Full audits with a real model were tried on Windows 11 only.</p>
          </div>
          <div>{COMMANDS.map(([l, t]) => <Command key={t} label={l} text={t} />)}</div>
        </section>
      </main>
      <Footer />
    </>
  )
}
