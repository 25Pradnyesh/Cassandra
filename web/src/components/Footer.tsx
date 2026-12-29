const COLUMNS: [string, [string, string][]][] = [
  ['Navigation', [['Proof', '#demo'], ['How it works', '#how'], ['Results', '#results'], ['Limits', '#limits']]],
  ['Use it', [['Sample report', '#/report'], ['Report with a failed agent', '#/report/broken'], ['Check another audit', '#/check'], ['Run it yourself', '#run'], ['Source code', 'https://github.com/25Pradnyesh/Cassandra']]],
  ['Built with', [['Slither', 'https://github.com/crytic/slither'], ['LangGraph', 'https://github.com/langchain-ai/langgraph'], ['SmartBugs Curated', 'https://github.com/smartbugs/smartbugs-curated']]],
]

export function Footer() {
  return (
    <footer className="footer">
      <div className="wrap footer-top">
        <div className="footer-brand">
          <a href="#/">Cassandra</a>
          <p>An AI auditor for Solidity contracts that shows its proof. It does not replace a human audit.</p>
          <p>Not related to Apache Cassandra, the database.</p>
          <p>Built by <a href="https://github.com/25Pradnyesh">Pradnyesh</a>.</p>
        </div>
        {COLUMNS.map(([title, links]) => (
          <nav key={title} aria-label={title}>
            <h2>{title}</h2>
            <ul>{links.map(([label, href]) => <li key={href}><a href={href}>{label}</a></li>)}</ul>
          </nav>
        ))}
      </div>
      <img className="footer-art" src="art/coast.webp" alt="" width="1344" height="756" loading="lazy" />
    </footer>
  )
}
