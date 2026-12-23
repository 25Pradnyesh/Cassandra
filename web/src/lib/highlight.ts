import { NEWLINE } from './matrix.ts'

export type Token = { kind: string; text: string }

const KEYWORD =
  'abstract|anonymous|as|assembly|break|calldata|case|catch|constant|constructor|continue|contract|default|delete|do|else|emit|enum|error|event|external|fallback|false|for|from|function|if|immutable|import|indexed|interface|internal|is|leave|let|library|memory|modifier|new|override|payable|pragma|private|public|pure|receive|return|returns|revert|solidity|storage|struct|super|switch|this|throw|true|try|type|unchecked|using|view|virtual|while'
const TYPE = 'address|bool|bytes\\d*|fixed|int\\d*|mapping|string|u?int\\d*|ufixed|var'
const TOKENS = new RegExp(
  [
    '(?<comment>\\/\\/[^\\n\\r]*|\\/\\*[\\s\\S]*?(?:\\*\\/|$))',
    '(?<string>"(?:\\\\.|[^"\\\\\\n\\r])*"?|\'(?:\\\\.|[^\'\\\\\\n\\r])*\'?)',
    `(?<keyword>\\b(?:${KEYWORD})\\b)`,
    `(?<type>\\b(?:${TYPE})\\b)`,
    '(?<number>\\b(?:0x[\\da-fA-F_]+|\\d[\\d_.]*(?:e\\d+)?)\\b)',
    '(?<call>[\\w$]+(?=\\s*\\())',
    '(?<name>[\\w$]+)',
  ].join('|'),
  'g',
)

// Invisible characters that reorder text can make source read differently from what compiles.
const HIDDEN = /[\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]/g
const reveal = (s: string) => s.replace(HIDDEN, (c) => `[U+${c.charCodeAt(0).toString(16).toUpperCase().padStart(4, '0')}]`)

/** One token list per line. Only ever rendered as text. */
export function highlight(source: string): Token[][] {
  const lines: Token[][] = [[]]
  const push = (kind: string, text: string) =>
    text.split(NEWLINE).forEach((part, i) => {
      if (i) lines.push([])
      if (part) lines.at(-1)!.push({ kind, text: reveal(part) })
    })
  let at = 0
  for (const m of source.matchAll(TOKENS)) {
    if (m.index > at) push('', source.slice(at, m.index))
    const kind = Object.entries(m.groups!).find(([, v]) => v !== undefined)![0]
    push(kind === 'name' ? '' : kind, m[0])
    at = m.index + m[0].length
  }
  push('', source.slice(at))
  if (!lines.at(-1)!.length) lines.pop() // the file ends with a newline
  return lines
}
