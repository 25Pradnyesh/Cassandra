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

export function Pipeline() {
  return (
    <ol className="plates">
      {STEPS.map((s, i) => (
        <li key={s.name} className="plate">
          <img src={`art/step${i + 1}.avif`} alt="" width="800" height="800" loading="lazy" />
          <div className="plate-text">
            <h3><span>{i + 1}</span> {s.name}</h3>
            <p>{s.text}</p>
            {i === 2 && <p className="agents">{AGENTS.join('; ')}.</p>}
            <p className="fails"><b>If it fails</b> {s.fails}</p>
          </div>
        </li>
      ))}
    </ol>
  )
}
