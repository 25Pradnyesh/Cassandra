import * as m from 'motion/react-m'
import { type KeyboardEvent, useRef } from 'react'
import { type Cell, className, type Matrix as Data, shortName } from '../lib/matrix.ts'

export const STATE_LABEL = { checked: 'Checked, quote verified', unproven: 'Not proven', unchecked: 'Not checked' } as const
export type Pick = { surface: string; fn: string }

const describe = (c: Cell, name: string) => {
  const bugs = c.findings.length ? `${c.findings.length} ${c.findings.length > 1 ? 'bugs' : 'bug'} reported. ` : ''
  const line = c.state === 'checked' ? `, line ${c.evidence[0]!.line}` : ''
  return `${className(c.surface)}, ${name}: ${bugs}${STATE_LABEL[c.state]}${line}`
}

function Face({ cell, compact }: { cell: Cell; compact: boolean }) {
  if (cell.findings.length) return <>!</>
  if (cell.state === 'checked') return <>{compact ? '' : 'L'}{cell.evidence[0]!.line}</>
  if (compact) return cell.state === 'unproven' ? <b>?</b> : null
  return <b>{cell.state === 'unproven' ? 'claim' : 'gap'}</b>
}

type Props = { data: Data; selected: Pick | null; onSelect: (p: Pick) => void; compact?: boolean; caption: string }

/** One tab stop; arrow keys, Home and End move between cells. */
export function Matrix({ data, selected, onSelect, compact = false, caption }: Props) {
  const table = useRef<HTMLTableElement>(null)
  const hasSelected = !!selected && data.surfaces.includes(selected.surface) && data.functions.includes(selected.fn)

  const onKeyDown = (e: KeyboardEvent) => {
    const at = (e.target as HTMLElement).dataset.at?.split(',').map(Number)
    if (!at) return
    let [r, c] = at as [number, number]
    const lastCol = data.functions.length - 1
    if (e.key === 'ArrowRight') c = Math.min(c + 1, lastCol)
    else if (e.key === 'ArrowLeft') c = Math.max(c - 1, 0)
    else if (e.key === 'ArrowDown') r = Math.min(r + 1, data.surfaces.length - 1)
    else if (e.key === 'ArrowUp') r = Math.max(r - 1, 0)
    else if (e.key === 'Home') c = 0
    else if (e.key === 'End') c = lastCol
    else return
    e.preventDefault()
    const buttons = table.current!.querySelectorAll<HTMLButtonElement>('button')
    buttons.forEach((b) => (b.tabIndex = -1))
    const next = buttons[r * data.functions.length + c]!
    next.tabIndex = 0
    next.focus()
  }

  return (
    <div className="matrix-scroll">
      <table ref={table} role="grid" className={compact ? 'matrix compact' : 'matrix'} onKeyDown={onKeyDown}>
        <caption className="visually-hidden">{caption}</caption>
        <thead>
          <tr>
            <td />
            {data.functions.map((fn) => (
              <th key={fn} scope="col"><span>{shortName(fn, data.functions)}</span></th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((row, r) => (
            <tr key={data.surfaces[r]}>
              <th scope="row">{className(data.surfaces[r]!)}</th>
              {row.map((cell, c) => {
                const on = hasSelected && selected.surface === cell.surface && selected.fn === cell.fn
                const kind = cell.findings.length ? 'bug' : cell.state
                return (
                  <td key={cell.fn} aria-selected={on}>
                    <button
                      type="button"
                      data-at={`${r},${c}`}
                      tabIndex={hasSelected ? (on ? 0 : -1) : r + c === 0 ? 0 : -1}
                      className="cell"
                      aria-label={describe(cell, shortName(cell.fn, data.functions))}
                      onClick={() => onSelect({ surface: cell.surface, fn: cell.fn })}
                    >
                      <m.span key={kind} className={`face ${kind}${kind === 'bug' && cell.state !== 'checked' ? ' gap' : ''}`} initial={{ opacity: 0 }} animate={{ opacity: 1 }} aria-hidden="true">
                        <Face cell={cell} compact={compact} />
                      </m.span>
                    </button>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Legend({ compact = false }: { compact?: boolean }) {
  return (
    <ul className="legend">
      <li><span className="face checked" aria-hidden="true">{compact ? '' : 'L'}42</span> checked, quoted line</li>
      <li><span className="face bug" aria-hidden="true">!</span> bug reported</li>
      {!compact && <li><span className="face unproven" aria-hidden="true"><b>claim</b></span> not proven</li>}
      <li><span className="face unchecked" aria-hidden="true">{!compact && <b>gap</b>}</span> not checked</li>
    </ul>
  )
}
