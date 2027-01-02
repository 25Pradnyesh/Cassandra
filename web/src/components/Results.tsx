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
      <p className="scale" aria-hidden="true"><span>0%</span><span>100%</span></p>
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

function ScoreSet({ title, version, found, flagged, children }: { title: string; version: string; found: Count[]; flagged?: Count[]; children: ReactNode }) {
  return (
    <article className="set">
      <div className="set-text">
        <h3>{title}</h3>
        <p className="set-version">{version}</p>
        {children}
      </div>
      <div>
        <Measure title="Bugs found, with the right class" rows={found} />
        {flagged && <Measure title="Clean contracts flagged (lower is better)" rows={flagged} />}
      </div>
    </article>
  )
}

const found = (name: string, s: Score, note?: string): Count => ({ name, hits: s.found, of: s.labels, note })
const flagged = (name: string, s: Score, note?: string): Count => ({ name, hits: s.cleanFlagged, of: s.clean, note })

export function Results() {
  const { logic, slitherLogic, logicAfterReading, dev, holdout, holdout2, slitherHoldout2, slitherHoldout2NoLow } = sixAgents
  const [cassandra, slither] = ['Cassandra', 'Slither'].map((tool) => (split: string) => saved(tool, split)) as [(s: string) => Score, (s: string) => Score]
  return (
    <section id="results" className="results wrap" aria-labelledby="results-title">
      <h2 id="results-title">Bug-finding results</h2>
      <p className="lead">
        These are small sets with one run per contract. They do not show that one tool is better. The upright mark is the score,
        from 0 to 100%. The hatched band is the 95% confidence interval. Smaller sets have wider bands.
      </p>

      <ScoreSet
        title="36 contracts it had never been run on"
        version="Newest version with six agents, January 2027. 36 buggy contracts, no clean ones."
        found={[found('Cassandra', holdout2), found('Slither', slitherHoldout2, 'all alerts'), found('Slither', slitherHoldout2NoLow, 'low-severity alerts hidden')]}
      >
        <p>
          Slither with all its alerts found more than Cassandra. With its low-severity alerts hidden it found one fewer. The bands
          overlap. Slither reported all 9 bugs that Cassandra missed, and Cassandra found 6 that Slither missed.
        </p>
        <p>
          Of the 9 misses, Cassandra reported 3 in the right place as another kind of bug. It dismissed 5 or called them minor
          because the contract as written can never receive or hold the money, and called 1 minor for another reason. The contracts are public, so the model may remember them.
        </p>
      </ScoreSet>

      <ScoreSet
        title="24 contracts, tested twice"
        version="Unseen in December, with five agents. Repeated on 2 January with the newest version. 12 buggy contracts, 12 clean."
        found={[found('Cassandra', holdout, 'January'), found('Cassandra', cassandra('holdout'), 'December'), found('Slither', slither('holdout'))]}
        flagged={[flagged('Cassandra', holdout, 'January'), flagged('Cassandra', cassandra('holdout'), 'December'), flagged('Slither', slither('holdout'))]}
      >
        <p>
          The tools differ by one bug. In December one of Cassandra's 12 came only from a Slither alert that it passed on. If its minor notes are
          counted, Cassandra flags 8 of 12 clean contracts in January and 5 in December. If Slither's low-severity alerts are hidden, it flags none and still finds 11 bugs.
        </p>
        <p>8 of the 12 bugs are unchecked calls, which Slither is good at. The buggy contracts are public, so the model may remember them.</p>
      </ScoreSet>

      <ScoreSet
        title="Money logic bugs"
        version="Version of 23 December with six agents. 10 buggy contracts, and 10 clean copies without the bug."
        found={[
          found('Cassandra', logic, 'as scored'),
          { name: 'Cassandra', hits: logicAfterReading.Cassandra, of: logic.labels, note: 'wrong matches removed' },
          found('Slither', slitherLogic, 'as scored'),
          { name: 'Slither', hits: logicAfterReading.Slither, of: slitherLogic.labels, note: 'wrong matches removed' },
        ]}
        flagged={[flagged('Cassandra', logic), flagged('Slither', slitherLogic)]}
      >
        <p>
          Slither is not built for these bugs, so this says little about the two tools in general. An AI model wrote the
          contracts and planted one bug in each buggy one. They are easier than real code.
        </p>
        <p>Each tool had one match that was a different problem on the same lines. The rows marked “wrong matches removed” leave those out. Claude read the matches after the run.</p>
        <p>If minor notes and Slither's alerts are counted, Cassandra's report had something on 8 of the 10 clean copies.</p>
      </ScoreSet>

      <ScoreSet
        title="Known contracts"
        version="Version of 23 December with six agents, next to the older one with five. 16 buggy contracts with 17 known bugs, 4 clean."
        found={[found('Cassandra', dev, 'six agents'), found('Cassandra', cassandra('dev'), 'five agents'), found('Slither', slither('dev'))]}
        flagged={[flagged('Cassandra', dev, 'six agents'), flagged('Cassandra', cassandra('dev'), 'five agents'), flagged('Slither', slither('dev'))]}
      >
        <p>
          These contracts come from SmartBugs Curated. We used them to tune the judge, and the judge changed between the two runs.
          The bands overlap, so this only shows that nothing got clearly worse. The new version missed one reentrancy bug that the
          old one found.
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
