import assert from 'node:assert/strict'
import { test } from 'node:test'
import { parseBundle, toBundle } from './load.ts'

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
