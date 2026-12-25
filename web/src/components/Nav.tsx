import type { MouseEvent } from 'react'

/** Same bar on every page: links left, stacked wordmark in the middle, one pill right. */
export function SiteNav() {
  const here = (page: string) => (location.hash.startsWith(page) ? 'page' : undefined)
  const skip = (e: MouseEvent) => {
    e.preventDefault() // a plain #main link would open the home page
    const title = document.querySelector<HTMLElement>('h1')
    if (!title) return
    title.tabIndex = -1
    title.dataset.skipped = '' // shows where the focus went
    title.focus()
  }
  return (
    <nav className="nav" aria-label="Main">
      <a className="skip button" href="#skip" onClick={skip}>Skip to content</a>
      <div className="nav-links">
        <a href="#demo">Proof</a>
        <a href="#how">How it works</a>
        <a href="#results">Results</a>
        <a href="#/check" aria-current={here('#/check')}>Check an audit</a>
      </div>
      <a className="wordmark" href="#/" aria-label="Cassandra, smart contract auditor: home">
        <span>Cassandra</span><span>Contract</span><span>Auditor</span>
      </a>
      <a className="pill" href="#/report" aria-current={here('#/report')}>Sample report</a>
    </nav>
  )
}
