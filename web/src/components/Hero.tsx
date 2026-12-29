import gsap from 'gsap'
import { useEffect, useRef } from 'react'
import { reducedMotion, useMedia } from '../lib/media.ts'
import { SiteNav } from './Nav.tsx'

/** Name, and how far the piece moves while the hero scrolls away. */
const ART: [string, number][] = [
  ['garland', -40], ['arch', 30], ['lynx', 45], ['lantern', 70], ['seer', 85],
  ['owl', -120], ['stag', -150], ['planet', -90], ['moth', -110], ['scarab', -170],
]

const BIG = ['garland', 'arch', 'lynx', 'seer'] // these have a smaller file for phones
const HIDDEN_ON_PHONES = ['lantern', 'moth', 'scarab'] // lazy, so phones never download them

export function Hero() {
  const scene = useRef<HTMLDivElement>(null)
  const calm = useMedia(reducedMotion)

  useEffect(() => {
    if (calm) return
    const ctx = gsap.context(() => {
      for (const [name, y] of ART) {
        gsap.to(`.art-${name}`, { y, ease: 'none', scrollTrigger: { trigger: scene.current, start: 'top top', end: 'bottom top', scrub: true } })
      }
    }, scene)
    return () => ctx.revert()
  }, [calm])

  return (
    <header className="hero">
      <div className="hero-card">
        <SiteNav />
        <div className="scene" ref={scene}>
          {ART.map(([name]) => (
            <picture key={name}>
              {BIG.includes(name) && <source media="(max-width: 760px)" srcSet={`art/${name}-small.avif`} />}
              <img className={`art art-${name}`} src={`art/${name}.avif`} alt="" fetchPriority={name === 'arch' || name === 'lynx' ? 'high' : undefined} loading={HIDDEN_ON_PHONES.includes(name) ? 'lazy' : undefined} />
            </picture>
          ))}
          <div className="hero-text">
            <p className="monogram" aria-hidden="true"><span>C</span><span>A</span></p>
            <p className="hero-date">XXIV · XII · MMXXVI</p>
            <h1><span>AI audits</span> <span>you can check</span> <span>line by line</span></h1>
            <a className="hero-down" href="#demo" aria-label="Go to the live demo">
              <svg viewBox="0 0 24 32" aria-hidden="true"><path d="M12 1v29M2 20l10 10 10-10" /></svg>
            </a>
          </div>
        </div>
      </div>
    </header>
  )
}
