import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { buildMatrix, className, isNote, quoteMatches, shortName } from './matrix.ts'
import type { Coverage, Finding, Report } from './types.ts'

const source = 'contract A {\n  function a() external {\n    x = 1; // set\n  }\n  function b() external {\n    y = 2;\n  }\n}'
const cov = (c: Partial<Coverage>): Coverage => ({
  surface: 'reentrancy', checked: false, claimed: false, evidence: [], functions: [], reason: '', ...c,
})
const finding = (f: Partial<Finding>): Finding => ({
  contract: 'A', function: 'a', lines: [3], bug_class: 'reentrancy', severity: 'high', title: 't', explanation: 'e',
  source: 'reentrancy', confidence: 1, references: [], status: 'unconfirmed', poc_path: null, ...f,
})
const report = (coverage: Coverage[], findings: Finding[] = []): Report => ({
  target: 'A.sol', findings, coverage, input_tokens: 0, output_tokens: 0, seconds: 0, error: '',
})
const good = { function: 'A.a', line: 3, quote: 'x = 1;', why: 'w' }

type QuoteCase = { line: string; quote: string; matches: boolean }
const quoteCases = JSON.parse(
  readFileSync(new URL('../../../tests/fixtures/quotes.json', import.meta.url), 'utf8'),
) as QuoteCase[]

test('checked, claimed and failed rows become cells in file order', () => {
  const m = buildMatrix(report([
    cov({ functions: ['A.b'], claimed: true, reason: 'no match' }),
    cov({ checked: true, functions: ['A.a'], evidence: [good] }),
    cov({ surface: 'access_control', functions: ['A.a', 'A.b'], reason: 'agent failed' }),
  ]), source)
  assert.deepEqual(m.functions, ['A.a', 'A.b'])
  assert.deepEqual(m.rows.map((r) => r.map((c) => c.state)), [['checked', 'unproven'], ['unchecked', 'unchecked']])
  assert.equal(m.rows[1]![0]!.reason, 'agent failed')
})

test('functions are ordered by first appearance, with $ names, constructor, and missing ones last', () => {
  const src = [
    'contract A {',
    '  constructor() {',
    '    x = 1;',
    '  }',
    '  function pay$() external {',
    '    y = 2;',
    '  }',
    '  modifier onlyOwner() {',
    '    _;',
    '  }',
    '}',
  ].join('\n')
  const m = buildMatrix(report([
    cov({ functions: ['A.missing', 'A.onlyOwner', 'A.pay$', 'A.constructor'] }),
  ]), src)
  assert.deepEqual(m.functions, ['A.constructor', 'A.pay$', 'A.onlyOwner', 'A.missing'])
})

test('quoteMatches agrees with the shared quote fixtures', () => {
  for (const { line, quote, matches } of quoteCases) {
    assert.equal(
      quoteMatches({ function: 'A.f', line: 1, quote, why: '' }, [line]),
      matches,
      `line=${JSON.stringify(line)} quote=${JSON.stringify(quote)}`,
    )
  }
})

test('a quote that is not on its line, or is missing, never counts as checked', () => {
  const state = (evidence: Coverage['evidence']) =>
    buildMatrix(report([cov({ checked: true, functions: ['A.a'], evidence })]), source).rows[0]![0]!.state
  assert.equal(state([good]), 'checked')
  assert.equal(state([{ ...good, line: 6 }]), 'unproven')
  assert.equal(state([{ ...good, quote: '// x' }]), 'unproven')
  assert.equal(state([]), 'unproven')
})

test('a bare report attributes its checked cells to the report', () => {
  const r = report([cov({ checked: true, functions: ['A.a'], evidence: [good] })])
  assert.equal(buildMatrix(r, '').rows[0]![0]!.label, 'Report says it was checked')
  assert.equal(buildMatrix(r, source).rows[0]![0]!.label, 'Checked, quote verified')
})

test('when two rows disagree the worse one wins', () => {
  const m = buildMatrix(report([
    cov({ functions: ['A.a'], reason: 'missed' }),
    cov({ checked: true, functions: ['A.a'], evidence: [good] }),
  ]), source)
  assert.equal(m.rows[0]![0]!.state, 'unchecked')
})

test('findings mark their cell, rejected ones do not, unknown pairs get a row, other does not', () => {
  const m = buildMatrix(report([cov({ checked: true, functions: ['A.a'], evidence: [good] })], [
    finding({}), finding({ status: 'rejected' }), finding({ bug_class: 'arithmetic', function: 'b' }), finding({ bug_class: 'other' }),
  ]), source)
  assert.equal(m.rows[0]![0]!.findings.length, 1)
  assert.deepEqual(m.surfaces, ['reentrancy', 'arithmetic'])
  assert.equal(m.rows[1]![1]!.findings.length, 1)
  assert.equal(m.rows[1]![1]!.state, 'unchecked')
})

test('money logic has its own row, just before other', () => {
  const m = buildMatrix(report([
    cov({ surface: 'other', functions: ['A.a'] }),
    cov({ surface: 'accounting', checked: true, functions: ['A.a'], evidence: [good] }),
    cov({ surface: 'time_manipulation', functions: ['A.a'] }),
  ]), source)
  assert.deepEqual(m.surfaces, ['time_manipulation', 'accounting', 'other'])
  assert.equal(className('accounting'), 'Money logic')
  assert.equal(m.rows[1]![0]!.state, 'checked')
})

test('a note stays in its cell but can be told apart from a bug', () => {
  const m = buildMatrix(report([cov({ checked: true, functions: ['A.a'], evidence: [good] })], [
    finding({ status: 'note' }), finding({}),
  ]), source)
  assert.deepEqual(m.rows[0]![0]!.findings.map(isNote), [true, false])
})

test('surfaces that are not bug classes, or name no function, are listed as gaps', () => {
  const m = buildMatrix(report([cov({ surface: 'slither', reason: 'crashed' }), cov({ reason: 'no functions found' })]), source)
  assert.equal(m.rows.length, 0)
  assert.deepEqual(m.gaps.map((g) => g.surface), ['slither', 'reentrancy'])
})

test('short names stay unique', () => {
  assert.equal(shortName('A.a', ['A.a', 'A.b']), 'a')
  assert.equal(shortName('A.a', ['A.a', 'B.a']), 'A.a')
})
