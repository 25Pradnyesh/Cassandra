import assert from 'node:assert/strict'
import { test } from 'node:test'
import { reducedMotion, showAnswer } from './media.ts'

test('scrolls to the updated claim only when it falls outside the visible viewport', (t) => {
  let frame: FrameRequestCallback
  let bottom = 500
  const scrollIntoView = t.mock.fn()
  Object.assign(globalThis, {
    window: { visualViewport: { offsetTop: 20, height: 500 } },
    requestAnimationFrame: (callback: FrameRequestCallback) => { frame = callback },
    matchMedia: (query: string) => ({ matches: query === reducedMotion }),
  })
  t.after(() => {
    for (const key of ['window', 'requestAnimationFrame', 'matchMedia']) Reflect.deleteProperty(globalThis, key)
  })
  const claim = {
    getBoundingClientRect: () => ({ top: 100, bottom }),
    scrollIntoView,
  } as unknown as Element

  showAnswer(claim)
  frame!(0)
  assert.equal(scrollIntoView.mock.callCount(), 0)

  showAnswer(claim)
  bottom = 540
  frame!(0)
  assert.deepEqual(scrollIntoView.mock.calls.map((call) => call.arguments), [[{ block: 'nearest', behavior: 'auto' }]])
})
