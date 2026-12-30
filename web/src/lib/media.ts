import { useEffect, useRef, useSyncExternalStore } from 'react'

export const reducedMotion = '(prefers-reduced-motion: reduce)'

export function showAnswer(el: Element | null) {
  if (!el) return
  requestAnimationFrame(() => {
    const { top, bottom } = el.getBoundingClientRect()
    const view = window.visualViewport
    const start = view?.offsetTop ?? 0
    if (top >= start && bottom <= start + (view?.height ?? window.innerHeight)) return
    el.scrollIntoView({ block: 'nearest', behavior: matchMedia(reducedMotion).matches ? 'auto' : 'smooth' })
  })
}

export function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (cb) => {
      const m = matchMedia(query)
      m.addEventListener('change', cb)
      return () => m.removeEventListener('change', cb)
    },
    () => matchMedia(query).matches,
    () => false, // built ahead for a desktop; other screens update right after
  )
}

/** Scrolls the code window, not the page, to a line. Runs again whenever `pick` changes. */
export function useLineInView(line: number | undefined, pick: unknown) {
  const box = useRef<HTMLDivElement>(null)
  const calm = useMedia(reducedMotion)
  useEffect(() => {
    const el = line && box.current?.querySelector<HTMLElement>(`[data-line="${line}"]`)
    if (!box.current || !el) return
    // The rects include CSS zoom, while scrollTop and clientHeight use local units.
    const zoom = box.current.currentCSSZoom ?? (Number(getComputedStyle(document.body).zoom) || 1)
    const offset = (el.getBoundingClientRect().top - box.current.getBoundingClientRect().top) / zoom
    const top = offset + box.current.scrollTop
    box.current.scrollTo({ top: top - box.current.clientHeight / 2 + el.clientHeight / 2, behavior: calm ? 'auto' : 'smooth' })
  }, [line, pick, calm])
  return box
}
