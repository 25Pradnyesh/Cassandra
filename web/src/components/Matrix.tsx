import * as m from 'motion/react-m'
import { type KeyboardEvent, useRef, useState } from 'react'
import { type Cell, className, isNote, type Matrix as Data, shortName } from '../lib/matrix.ts'
import { reducedMotion } from '../lib/media.ts'

export const STATE_LABEL = { checked: 'Checked, quote verified', unproven: 'Not proven', unchecked: 'Not checked' } as const
export type Pick = { surface: string; fn: string }

const bugsIn = (c: Cell) => c.findings.filter((f) => !isNote(f)).length

/** One short line about a cell: its accessible name, and what to announce when it is picked. */
export const describe = (c: Cell, name: string) => {
  const n = bugsIn(c)
  const bugs = n ? `${n} ${n > 1 ? 'bugs' : 'bug'} reported. ` : ''
  const line = c.state === 'checked' ? `, line ${c.evidence[0]!.line}` : ''
  return `${className(c.surface)}, ${name}: ${bugs}${STATE_LABEL[c.state]}${line}`
}

/** Below 1024 px the answer is not beside the grid, so bring it on screen after a pick. */
export const showAnswer = (el: Element | null) => {
  if (!matchMedia('(max-width: 1023px)').matches) return
  requestAnimationFrame(() => el?.scrollIntoView({ block: 'nearest', behavior: matchMedia(reducedMotion).matches ? 'auto' : 'smooth' }))
}

function Face({ cell, compact }: { cell: Cell; compact: boolean }) {
  if (bugsIn(cell)) return <>!</>
  if (cell.state === 'checked') return <>{compact ? '' : 'L'}{cell.evidence[0]!.line}</>
  if (compact) return cell.state === 'unproven' ? <b>?</b> : null
  return <b>{cell.state === 'unproven' ? 'claim' : 'gap'}</b>
}

type Props = { data: Data; selected: Pick | null; onSelect: (p: Pick) => void; compact?: boolean; caption: string }

/** One tab stop; arrow keys, Home and End move between cells. */
export function Matrix({ data, selected, onSelect, compact = false, caption }: Props) {
  const table = useRef<HTMLTableElement>(null)
  const row = data.surfaces.indexOf(selected?.surface ?? '')
  const col = data.functions.indexOf(selected?.fn ?? '')
  const picked = row >= 0 && col >= 0 ? `${row},${col}` : ''
  // The tab stop follows focus, and goes back to the selected cell when the selection changes.
  const [focus, setFocus] = useState({ at: '', picked: '', data })
  const stop = (focus.data === data && focus.picked === picked && focus.at) || picked || '0,0'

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
    table.current!.querySelector<HTMLButtonElement>(`[data-at="${r},${c}"]`)!.focus()
  }

  return (
    <div className="matrix-scroll">
      <table ref={table} role="grid" className={compact ? 'matrix compact' : 'matrix'} onKeyDown={onKeyDown}>
        <caption className="visually-hidden">{caption}</caption>
        <thead>
          <tr>
            <td />
            {data.functions.map((fn, c) => (
              <th key={fn} scope="col" className={picked && c === col ? 'on' : undefined}><span>{shortName(fn, data.functions)}</span></th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((cells, r) => (
            <tr key={data.surfaces[r]}>
              <th scope="row" className={picked && r === row ? 'on' : undefined}>{className(data.surfaces[r]!)}</th>
              {cells.map((cell, c) => {
                const at = `${r},${c}`
                const kind = bugsIn(cell) ? 'bug' : cell.state
                return (
                  <td key={cell.fn} aria-selected={at === picked}>
                    <button
                      type="button"
                      data-at={at}
                      tabIndex={at === stop ? 0 : -1}
                      onFocus={() => setFocus({ at, picked, data })}
                      className="cell"
                      aria-pressed={at === picked}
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
