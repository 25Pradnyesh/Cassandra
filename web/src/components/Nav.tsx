/** Same bar on every page: links left, stacked wordmark in the middle, one pill right. */
export function SiteNav() {
  return (
    <nav className="nav" aria-label="Main">
      <div className="nav-links">
        <a href="#demo">Proof</a>
        <a href="#how">How it works</a>
        <a href="#results">Results</a>
        <a href="#limits">Limits</a>
        <a href="#/check">Check an audit</a>
      </div>
      <a className="wordmark" href="#/" aria-label="Cassandra, smart contract auditor: home">
        <span>Cassandra</span><span>Contract</span><span>Auditor</span>
      </a>
      <a className="pill" href="#/report">Report</a>
    </nav>
  )
}
