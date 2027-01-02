import type { Ref } from 'react'
import { type Cell, className, isNote, STATE_LABEL } from '../lib/matrix.ts'

const STATUS: Record<string, string> = {
  confirmed: 'Confirmed by an exploit test',
  unconfirmed: 'Unconfirmed',
  note: 'Note, the judge did not count it as a bug',
  unreviewed: 'Not reviewed by the judge',
}
export const statusLabel = (status: string) => STATUS[status] ?? status

/** What the report says about one bug class in one function, with its proof or its reason. */
export function Claim({ cell, name, quoteRef, linked }: { cell: Cell; name: string; quoteRef?: Ref<HTMLQuoteElement>; linked?: boolean }) {
  const [bug, ...more] = cell.findings.filter((f) => !isNote(f))
  const checked = cell.state === 'checked'
  return (
    <div className={`claim ${bug ? 'bug' : cell.state}`}>
      <p className="claim-state">
        {bug && <span className="tag tag-bug">Bug reported</span>}
        <span className={checked ? 'tag tag-checked' : 'tag tag-gap'}>{cell.label}</span>
      </p>
      <h3>
        {bug ? bug.title : checked
          ? <>{cell.label === STATE_LABEL.reported && 'The report says '}<code>{name}</code> was checked for {className(cell.surface).toLowerCase()} bugs</>
          : cell.state === 'unchecked'
            ? <><code>{name}</code> was not checked for {className(cell.surface).toLowerCase()} bugs</>
            : <>No proof that <code>{name}</code> was checked for {className(cell.surface).toLowerCase()} bugs</>}
      </h3>
      {bug && (
        <p className="claim-meta">
          <code>{name}</code>, {bug.severity} severity, {statusLabel(bug.status).toLowerCase()}
          {more.length > 0 && `, and ${more.length} more in this cell`}
        </p>
      )}
      {checked ? cell.evidence.map((e, i) => (
        <blockquote key={i} ref={i === 0 ? quoteRef : undefined}>
          <p className="quote"><span className="line-ref">line {e.line}</span> <mark data-for={linked ? e.line : undefined}>{e.quote.trim()}</mark></p>
          <p className="why">{e.why}</p>
        </blockquote>
      )) : (
        <>
          {cell.reason?.includes('agent failed') && <p className="why">The agent for this kind of bug did not finish.</p>}
          <p className="why reason">{cell.reason}</p>
          {cell.evidence.map((e, i) => (
            <p key={i} className="quote"><span className="line-ref">claimed line {e.line}</span> <code>{e.quote.trim()}</code></p>
          ))}
        </>
      )}
      {cell.findings.filter(isNote).map((f, i) => (
        <p key={i} className="claim-meta">{f.title}. {statusLabel(f.status)}.</p>
      ))}
    </div>
  )
}
