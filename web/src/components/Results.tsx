import { ScrollTrigger } from 'gsap/ScrollTrigger'
import type { ReactNode } from 'react'
import results from '../data/results.json'

type Score = { found: number; labels: number; cleanFlagged: number; clean: number; errors: number }
type Count = { name: string; hits: number; of: number; note?: string }

const { auditors, sixAgents } = results.detection
const saved = (tool: string, split: string) => (auditors.find((a) => a.name === tool)!.splits as Partial<Record<string, Score>>)[split]!

/** 95% Wilson interval, the same formula and rounding as evals/score.py. */
function interval(hits: number, n: number): [number, number] {
  const z2 = 1.96 ** 2
  const mid = (hits + z2 / 2) / (n + z2)
  const half = (1.96 * Math.sqrt((hits * (n - hits)) / n + z2 / 4)) / (n + z2)
  const round = (x: number) => Math.round(x * 1000) / 1000
  return [round(Math.max(0, mid - half)), round(Math.min(1, mid + half))]
}
const percent = (n: number) => `${Math.round(n * 100)}%`

function Measure({ title, rows }: { title: string; rows: Count[] }) {
  return (
    <div className="measure">
      <h4>{title}</h4>
      <ul>
        {rows.map(({ name, hits, of, note }) => {
          const [low, high] = interval(hits, of)
          return (
            <li key={`${name} ${note}`}>
              <p className="score-name"><b>{name}</b>{note && <span> {note}</span>}</p>
              <div className="axis" aria-hidden="true">
                <span className="ci" style={{ left: percent(low), right: percent(1 - high) }} />
                <span className="dot" style={{ left: percent(hits / of) }} />
              </div>
              <p className="score-text"><b>{hits} of {of}</b> <span>95% CI {percent(low)} to {percent(high)}</span></p>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function ScoreSet({ title, version, found, flagged, children }: { title: string; version: string; found: Count[]; flagged: Count[]; children: ReactNode }) {
  return (
    <article className="set">
      <div className="set-text">
        <h3>{title}</h3>
        <p className="set-version">{version}</p>
        {children}
      </div>
      <div>
        <Measure title="Bugs found, with the right class" rows={found} />
        <Measure title="Clean contracts flagged (lower is better)" rows={flagged} />
      </div>
    </article>
  )
}

const found = (name: string, s: Score, note?: string): Count => ({ name, hits: s.found, of: s.labels, note })
const flagged = (name: string, s: Score, note?: string): Count => ({ name, hits: s.cleanFlagged, of: s.clean, note })

export function Results() {
  const { logic, slitherLogic, logicAfterReading, dev } = sixAgents
  const [cassandra, slither] = ['Cassandra', 'Slither'].map((tool) => (split: string) => saved(tool, split)) as [(s: string) => Score, (s: string) => Score]
  return (
    <section id="results" className="results wrap" aria-labelledby="results-title">
      <h2 id="results-title">Bug-finding results</h2>
      <p className="lead">
        Small sets, one run per contract. They do not show that one tool is better than the other. The upright mark is the
        score, from 0 to 100%. The hatched band is its 95% confidence interval: the smaller the set, the wider the band.
      </p>

      <ScoreSet
        title="Contracts it had never been run on"
        version="Five-agent version. 12 buggy contracts, 12 clean."
        found={[found('Cassandra', cassandra('holdout')), found('Slither', slither('holdout'))]}
        flagged={[flagged('Cassandra', cassandra('holdout')), flagged('Slither', slither('holdout'))]}
      >
        <p>
          The tools differ by one bug, and one of Cassandra's 12 came only from a Slither alert it passed on. With minor remarks
          counted, Cassandra flags 5 of 12 clean contracts. With its low-severity alerts hidden, Slither flags none and still finds 11 bugs.
        </p>
        <p>8 of the 12 bugs are unchecked calls, which Slither is good at. The buggy contracts are public, so the model may remember them.</p>
      </ScoreSet>

      <ScoreSet
        title="Money logic bugs"
        version="Current version, six agents. 10 buggy contracts, 10 clean twins."
        found={[
          found('Cassandra', logic, 'by the scoring rule'),
          { name: 'Cassandra', hits: logicAfterReading.Cassandra, of: logic.labels, note: 'after reading each hit' },
          found('Slither', slitherLogic, 'by the scoring rule'),
          { name: 'Slither', hits: logicAfterReading.Slither, of: slitherLogic.labels, note: 'after reading each hit' },
        ]}
        flagged={[flagged('Cassandra', logic), flagged('Slither', slitherLogic)]}
      >
        <p>
          Slither is not built for this kind of bug, so this says little about the two tools in general. An AI model wrote the
          contracts and planted one bug in each buggy one. That is easier than real code.
        </p>
        <p>One hit of each tool was a different problem on the planted lines. The rows “after reading each hit” leave those out.</p>
        <p>With minor remarks and Slither's alerts counted, Cassandra's report had something on 8 of the 10 clean twins.</p>
      </ScoreSet>

      <ScoreSet
        title="Known contracts"
        version="Current version, six agents, next to the older one. 16 buggy contracts with 17 labelled bugs, 4 clean."
        found={[found('Cassandra', dev, 'six agents'), found('Cassandra', cassandra('dev'), 'five agents'), found('Slither', slither('dev'))]}
        flagged={[flagged('Cassandra', dev, 'six agents'), flagged('Cassandra', cassandra('dev'), 'five agents'), flagged('Slither', slither('dev'))]}
      >
        <p>
          From SmartBugs Curated. This set was used to tune the judge, which also changed between the two runs, and the bands
          overlap. So it only shows that nothing got clearly worse. One reentrancy bug found before was missed this time.
        </p>
      </ScoreSet>

      <details className="older" onToggle={() => ScrollTrigger.refresh()}>
        <summary>Two older sets</summary>
        <ScoreSet
          title="New contracts written for this project"
          version="Older five-agent version, before the judge learned to separate bugs from notes. 8 buggy contracts, 8 clean."
          found={[found('Cassandra', cassandra('fresh')), found('Slither', slither('fresh'))]}
          flagged={[flagged('Cassandra', cassandra('fresh')), flagged('Slither', slither('fresh'))]}
        >
          <p>That version was noisy. An AI model wrote the contracts, with one planted bug in each buggy one, so they are easier than real code. The set was later used for tuning.</p>
        </ScoreSet>
        <ScoreSet
          title="Larger known set"
          version="Slither only: there is no Cassandra result for this set. 125 buggy contracts, 12 clean."
          found={[found('Slither', slither('test'))]}
          flagged={[flagged('Slither', slither('test'))]}
        >
          <p>From SmartBugs Curated. Slither crashed on {slither('test').errors} contracts, and those count as misses.</p>
        </ScoreSet>
      </details>
    </section>
  )
}
