import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import Lenis from 'lenis'
import { domAnimation, LazyMotion, MotionConfig } from 'motion/react'
import { useEffect, useSyncExternalStore } from 'react'
import { Landing } from './components/Landing.tsx'
import { ReportPage } from './components/ReportPage.tsx'
import { reducedMotion, useMedia } from './lib/media.ts'

gsap.registerPlugin(ScrollTrigger)

const onHash = (cb: () => void) => {
  addEventListener('hashchange', cb)
  return () => removeEventListener('hashchange', cb)
}

export function App() {
  const hash = useSyncExternalStore(onHash, () => location.hash)
  const isReport = hash.startsWith('#/report')
  const calm = useMedia(reducedMotion)
  const touch = useMedia('(pointer: coarse)')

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
  }, [calm, touch, isReport])

  useEffect(() => {
    document.title = isReport ? 'Report · Cassandra, the smart contract auditor' : 'Cassandra, the smart contract auditor'
    const target = !isReport && location.hash.length > 1 ? document.getElementById(location.hash.slice(1)) : null
    if (target) target.scrollIntoView()
    else scrollTo(0, 0)
  }, [isReport])

  return (
    <LazyMotion features={domAnimation} strict>
      <MotionConfig reducedMotion="user" transition={{ duration: 0.18, ease: 'easeOut' }}>
        {isReport ? <ReportPage sample={hash === '#/report/broken' ? 'broken' : 'healthy'} /> : <Landing />}
      </MotionConfig>
    </LazyMotion>
  )
}
