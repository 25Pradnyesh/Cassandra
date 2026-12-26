import assert from 'node:assert/strict'
import { test } from 'node:test'
import { highlight } from './highlight.ts'

const lineText = (src: string) => highlight(src).map((tokens) => tokens.map((t) => t.text).join('')).join('\n')

test('reveals hidden characters in code, comments and strings', () => {
  const hidden = [
    ['\u202E', '[U+202E]'],
    ['\u200B', '[U+200B]'],
    ['\uFEFF', '[U+FEFF]'],
    ['\u2066', '[U+2066]'],
  ] as const
  for (const [ch, tag] of hidden) {
    assert.equal(lineText(`x = 1${ch};`), `x = 1${tag};`)
    assert.equal(lineText(`// note ${ch}`), `// note ${tag}`)
    assert.equal(lineText(`/* ${ch} */`), `/* ${tag} */`)
    assert.equal(lineText(`"hi ${ch}"`), `"hi ${tag}"`)
    assert.equal(lineText(`'hi ${ch}'`), `'hi ${tag}'`)
  }
})

test('keeps line count for LF, CRLF and CR line endings', () => {
  for (const eol of ['\n', '\r\n', '\r']) {
    assert.equal(highlight(['a', 'b', 'c'].join(eol)).length, 3)
    assert.equal(highlight(['a', 'b', ''].join(eol)).length, 2)
    assert.equal(highlight(`/* a${eol}b${eol}c */`).length, 3)
  }
})

test('joined tokens equal the source when there are no hidden characters', () => {
  const src = [
    '// SPDX-License-Identifier: MIT',
    'contract Vault {',
    '  uint256 public total = 0x10;',
    '  function deposit() external payable {',
    '    emit Deposited(msg.sender, "ok");',
    '  }',
    '}',
  ].join('\n')
  assert.equal(lineText(src), src)
})
