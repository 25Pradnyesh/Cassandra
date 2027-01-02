import { type RefObject, useLayoutEffect, useRef } from 'react'
import { useMedia } from './media.ts'

/**
 * A thread runs from each element with `data-for` (one line number, or several with commas) to those lines in the
 * code window, as in the demo. The selected grid cell, if there is one, is joined to its quote. `pick` says what is
 * shown, so a change draws them again.
 */
export function useThreads(grid: RefObject<HTMLElement | null>, code: RefObject<HTMLElement | null>, pick: unknown) {
  const threads = useRef<SVGPathElement>(null)
  const stacked = useMedia('(max-width: 1023px)')
  useLayoutEffect(() => {
    const [box, view, path] = [grid.current, code.current, threads.current]
    if (!box || !view || !path) return
    const place = () => {
      const o = box.getBoundingClientRect()
      const v = view.getBoundingClientRect()
      const from = [...box.querySelectorAll<HTMLElement>('[data-for]')]
      const d = from.flatMap((el) => {
        const q = el.getClientRects()[0]
        if (!q) return [] // not shown
        const to = q.top + q.height / 2
        if (to < (stacked ? v.bottom : 0)) return [] // scrolled past, or under the code window
        return el.dataset.for!.split(',').map((n) => {
          const line = view.querySelector(`[data-line="${n}"]`)?.getBoundingClientRect()
          const y = line ? line.top + line.height / 2 : -1
          if (!line || y < v.top || y > v.bottom) return '' // scrolled out of the window
          const x = v.right - o.left
          const knot = (at: number) => `M${at - 3} ${y - o.top - 3}h6v6h-6zM${at - 1} ${y - o.top - 1}h2v2h-2z` // solid, though the path has no fill
          if (stacked) return `M${q.right - o.left} ${to - o.top}H${x - 7}V${y - o.top}${knot(x - 7)}`
          const row = el.closest('.quote, .finding-where') // stop before its text, not in it
          const end = (row ? row.getBoundingClientRect().left - 5 : q.left) - o.left
          const mid = (x + end) / 2
          return `M${x} ${y - o.top}C${mid} ${y - o.top} ${mid} ${to - o.top} ${end} ${to - o.top}${knot(x)}`
        })
      })

      const scroll = box.querySelector('.matrix-scroll')
      const cell = scroll?.querySelector('[aria-selected="true"] .cell')
      const quote = from.find((el) => el.closest('.claim'))?.getClientRects()[0]
      if (scroll && cell && quote) {
        const c = cell.getBoundingClientRect()
        const s = scroll.getBoundingClientRect()
        const names = cell.closest('tr')!.querySelector('th')!.getBoundingClientRect().right
        const right = s.left + scroll.clientWidth
        const hidden = c.right <= names + 1 || c.left >= right - 1 || (stacked && Math.min(c.top, quote.bottom) < v.bottom)
        const x = Math.min(c.right, right - 1) - o.left
        if (!hidden) d.push(`M${x} ${c.top - o.top}V${s.top - o.top - 4}H${s.right - o.left}V${quote.top + quote.height / 2 - o.top}H${quote.right - o.left}`)
      }
      path.setAttribute('d', d.join(''))
    }
    place()
    const resize = new ResizeObserver(place)
    for (const el of [box, view]) resize.observe(el)
    // Capture also hears the code window and the grid, which scroll on their own.
    window.addEventListener('scroll', place, { passive: true, capture: true })
    return () => {
      resize.disconnect()
      window.removeEventListener('scroll', place, { capture: true })
    }
  }, [grid, code, pick, stacked])
  return threads
}
