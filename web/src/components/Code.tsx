import { useMemo, type Ref } from 'react'
import { highlight } from '../lib/highlight.ts'

export type Marks = { verified: number[]; finding: number[] }
type Props = {
  source: string
  filename: string
  marks: Marks
  from?: number
  to?: number
  ref?: Ref<HTMLDivElement>
}

/** Read-only source window. Lines `from` to `to` (1-based) or the whole file. */
export function Code({ source, filename, marks, from = 1, to, ref }: Props) {
  const lines = useMemo(() => highlight(source), [source])
  const last = Math.min(to ?? lines.length, lines.length)
  return (
    <div className="code">
      <div className="code-bar">
        <span className="code-file">{filename}</span>
        <span>{from === 1 && last === lines.length ? `${last} lines` : `lines ${from} to ${last} of ${lines.length}`}</span>
      </div>
      <div className="code-scroll" ref={ref} tabIndex={0} role="region" aria-label={`Source of ${filename}`} data-lenis-prevent={to === undefined ? '' : undefined}>
        <pre>
          {lines.slice(from - 1, last).map((tokens, i) => {
            const n = from + i
            const verified = marks.verified.includes(n)
            const finding = marks.finding.includes(n)
            return (
              <div key={n} data-line={n} className={`line${verified ? ' verified' : ''}${finding ? ' finding' : ''}`}>
                <span className="line-no">{n}</span>
                <code>
                  {tokens.map((t, k) => (t.kind ? <span key={k} className={`t-${t.kind}`}>{t.text}</span> : t.text))}
                </code>
                {(verified || finding) && (
                  <span className="visually-hidden">{verified ? ' (quoted line)' : ''}{finding ? ' (reported line)' : ''}</span>
                )}
              </div>
            )
          })}
        </pre>
      </div>
    </div>
  )
}
