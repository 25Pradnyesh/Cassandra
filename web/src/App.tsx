import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import Lenis from 'lenis'
import { domAnimation, LazyMotion, MotionConfig } from 'motion/react'
import { useEffect, useRef, useSyncExternalStore } from 'react'
import { CheckPage } from './components/CheckPage.tsx'
import { Landing } from './components/Landing.tsx'
import { ReportPage } from './components/ReportPage.tsx'
import { reducedMotion, useMedia } from './lib/media.ts'

gsap.registerPlugin(ScrollTrigger)

const onHash = (cb: () => void) => {
  addEventListener('hashchange', cb)
  return () => removeEventListener('hashchange', cb)
}
const NAME = 'Cassandra, the smart contract auditor'
const TITLE = { home: NAME, report: `Report · ${NAME}`, check: `Check another audit · ${NAME}` }

export function App() {
  const hash = useSyncExternalStore(onHash, () => location.hash)
  const page = hash.startsWith('#/report') ? 'report' : hash.startsWith('#/check') ? 'check' : 'home'
  const calm = useMedia(reducedMotion)
  const touch = useMedia('(pointer: coarse)')
  const last = useRef<string | null>(null) // the page shown before this one

  useEffect(() => {
    if (calm || touch) return
    const lenis = new Lenis({ anchors: true })
    const raf = (t: number) => lenis.raf(t * 1000)
    lenis.on('scroll', ScrollTrigger.update)
    gsap.ticker.add(raf)
    return () => {
      gsap.ticker.remove(raf)
      lenis.destroy()
    }
  }, [calm, touch, page])

  useEffect(() => {
    const before = last.current
    last.current = page
    document.title = TITLE[page]
    const section = page === 'home' && !hash.startsWith('#/') ? document.getElementById(hash.slice(1)) : null
    if (section && before === page) return // the browser or Lenis is already on its way
    if (section) section.scrollIntoView()
    else scrollTo(0, 0)
    if (before === null) return
    // The link that was used is gone, so tell keyboard and screen reader users where they are now.
    const heading = (section ?? document).querySelector<HTMLElement>('h1, h2')
    if (!heading) return
    heading.tabIndex = -1
    heading.focus({ preventScroll: true })
  }, [hash, page])

  return (
    <LazyMotion features={domAnimation} strict>
      <MotionConfig reducedMotion="user" transition={{ duration: 0.18, ease: 'easeOut' }}>
        {page === 'report' ? <ReportPage sample={hash === '#/report/broken' ? 'broken' : 'healthy'} /> : page === 'check' ? <CheckPage /> : <Landing />}
      </MotionConfig>
    </LazyMotion>
  )
}
