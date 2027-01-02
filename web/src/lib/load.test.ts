import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import { setImmediate } from 'node:timers/promises'
import { followJob, parseBundle, startJob, toBundle } from './load.ts'

const minimalReport = (overrides: Record<string, unknown> = {}) => ({
  target: 'contracts/Vault.sol',
  coverage: [{ surface: 'reentrancy', checked: true }],
  ...overrides,
})

test('accepts a bundle and keeps optional defaults', () => {
  const b = parseBundle(JSON.stringify({
    filename: 'Vault.sol',
    report: minimalReport({ findings: [{ contract: 'V', function: 'f', bug_class: 'reentrancy', severity: 'high', title: 't', explanation: 'e', source: 's', confidence: 0.9 }] }),
  }))
  assert.equal(b.filename, 'Vault.sol')
  assert.equal(b.source, '')
  assert.equal(b.report.input_tokens, 0)
  assert.equal(b.report.output_tokens, 0)
  assert.equal(b.report.seconds, 0)
  assert.equal(b.report.error, '')
  assert.deepEqual(b.report.coverage[0], {
    surface: 'reentrancy', checked: true, claimed: false, evidence: [], functions: [], reason: '',
  })
  assert.deepEqual(b.report.findings[0], {
    contract: 'V', function: 'f', lines: [], bug_class: 'reentrancy', severity: 'high', title: 't', explanation: 'e',
    source: 's', confidence: 0.9, references: [], status: 'unconfirmed', poc_path: null,
  })
})

test('accepts a bare report and takes the filename from Windows or POSIX paths', () => {
  assert.equal(toBundle(minimalReport({ target: 'C:\\audit\\src\\Token.sol' })).filename, 'Token.sol')
  assert.equal(toBundle(minimalReport({ target: '/home/user/audit/Vault.sol' })).filename, 'Vault.sol')
  const bare = toBundle(minimalReport())
  assert.equal(bare.source, '')
  assert.deepEqual(bare.report.findings, [])
})

test('rejects invalid inputs', () => {
  assert.throws(() => parseBundle('{not json'), /not valid JSON/)
  assert.throws(() => toBundle([]), /not an object/)
  assert.throws(() => toBundle({ target: 'A.sol' }), /no coverage list/)
  assert.throws(
    () => toBundle(minimalReport({ coverage: [{ surface: 'reentrancy', checked: true, evidence: [{ function: 'A.f', line: '3', quote: 'x', why: 'w' }] }] })),
    /whole number/,
  )
  assert.throws(
    () => toBundle(minimalReport({ coverage: [{ surface: 'reentrancy', checked: true, evidence: [{ function: 'A.f', line: 3.5, quote: 'x', why: 'w' }] }] })),
    /whole number/,
  )
  assert.throws(
    () => toBundle(minimalReport({ coverage: [{ surface: 'reentrancy', checked: 'yes' }] })),
    /true or false/,
  )
  assert.throws(
    () => toBundle(minimalReport({ coverage: [{ surface: 'reentrancy', checked: true, functions: [123] }] })),
    /not text/,
  )
})

const jobUrl = '/api/audits/job'

function mockJob(t: TestContext, ...answers: (Response | Promise<Response>)[]) {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  Reflect.set(globalThis, 'window', { setTimeout, clearTimeout })
  t.after(() => { Reflect.deleteProperty(globalThis, 'window') })
  const fetch = t.mock.method(globalThis, 'fetch', async () => answers.shift()!)
  const on = {
    seconds: t.mock.fn(), done: t.mock.fn(), failed: t.mock.fn(), stopped: t.mock.fn(),
  }
  return { fetch, on }
}

test('followJob reports queue position, seconds and the result, then stops polling', async (t) => {
  const result = { report: 'finished' }
  const { fetch, on } = mockJob(t,
    Response.json({ status: 'waiting', ahead: 2 }),
    Response.json({ status: 'running', seconds: 1.6 }),
    Response.json({ status: 'done', seconds: 3.4, result }),
  )
  const waiting = t.mock.fn()
  followJob(jobUrl, { ...on, waiting })
  await setImmediate()
  assert.deepEqual(waiting.mock.calls.map((call) => call.arguments), [['Waiting, 2 before this one']])
  t.mock.timers.tick(2000)
  await setImmediate()
  assert.deepEqual(waiting.mock.calls.map((call) => call.arguments), [['Waiting, 2 before this one'], ['']])
  assert.equal(on.done.mock.callCount(), 0)
  t.mock.timers.tick(2000)
  await setImmediate()
  t.mock.timers.tick(10000)
  await setImmediate()
  assert.equal(fetch.mock.callCount(), 3)
  assert.deepEqual(on.seconds.mock.calls.map((call) => call.arguments), [[0], [2], [3]])
  assert.deepEqual(on.done.mock.calls.map((call) => call.arguments), [[result]])
  assert.equal(on.failed.mock.callCount(), 0)
})

test('followJob fails once after five consecutive misses and resets after a good answer', async (t) => {
  const unavailable = () => Response.json({}, { status: 503 })
  const { fetch, on } = mockJob(t,
    ...Array.from({ length: 4 }, unavailable),
    Response.json({ status: 'running', seconds: 8 }),
    ...Array.from({ length: 5 }, unavailable),
  )
  followJob(jobUrl, on)
  await setImmediate()
  for (let i = 0; i < 8; i++) {
    t.mock.timers.tick(2000)
    await setImmediate()
  }
  assert.equal(fetch.mock.callCount(), 9)
  assert.equal(on.failed.mock.callCount(), 0)
  t.mock.timers.tick(2000)
  await setImmediate()
  t.mock.timers.tick(10000)
  await setImmediate()
  assert.equal(fetch.mock.callCount(), 10)
  assert.deepEqual(on.failed.mock.calls.map((call) => call.arguments), [['Lost contact with the local server.']])
})

test('followJob reports a 404 as a job no longer in memory', async (t) => {
  const { fetch, on } = mockJob(t, Response.json({}, { status: 404 }))
  followJob(jobUrl, on)
  await setImmediate()
  t.mock.timers.tick(10000)
  await setImmediate()
  assert.equal(fetch.mock.callCount(), 1)
  assert.deepEqual(on.failed.mock.calls.map((call) => call.arguments), [['It is no longer in memory. Start it again.']])
})

test('followJob calls stopped and stops polling when the server reports stopped', async (t) => {
  const { fetch, on } = mockJob(t, Response.json({ status: 'stopped' }))
  followJob(jobUrl, on)
  await setImmediate()
  t.mock.timers.tick(10000)
  await setImmediate()
  assert.equal(fetch.mock.callCount(), 1)
  assert.equal(on.stopped.mock.callCount(), 1)
  assert.equal(on.done.mock.callCount(), 0)
  assert.equal(on.failed.mock.callCount(), 0)
})

test('cancelling followJob clears a scheduled poll and ignores an in-flight answer', async (t) => {
  let respond!: (answer: Response) => void
  const pending = new Promise<Response>((resolve) => { respond = resolve })
  const { fetch, on } = mockJob(t, Response.json({ status: 'running' }), pending)

  const cancel = followJob(jobUrl, on)
  await setImmediate()
  cancel()
  t.mock.timers.tick(10000)
  await setImmediate()
  assert.equal(fetch.mock.callCount(), 1)

  followJob(jobUrl, on)()
  respond(Response.json({ status: 'done' }))
  await setImmediate()
  t.mock.timers.tick(10000)
  await setImmediate()
  assert.equal(fetch.mock.callCount(), 2)
  assert.equal(on.seconds.mock.callCount(), 1)
  assert.equal(on.done.mock.callCount(), 0)
  assert.equal(on.failed.mock.callCount(), 0)
  assert.equal(on.stopped.mock.callCount(), 0)
})

test('startJob reports a 409 as a full queue', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => Response.json({}, { status: 409 }))
  await assert.rejects(startJob('/api/audits', {}), {
    message: 'The audit queue is full. Wait for a job to finish, then try again.',
  })
})
