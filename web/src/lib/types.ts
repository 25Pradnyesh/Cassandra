// Mirrors src/cassandra_audit/schema.py
export type Finding = {
  contract: string
  function: string
  lines: number[]
  bug_class: string
  severity: string
  title: string
  explanation: string
  source: string
  confidence: number
  references: string[]
  status: string
  poc_path: string | null
}
export type Evidence = { function: string; line: number; quote: string; why: string }
export type Coverage = {
  surface: string
  checked: boolean
  claimed: boolean
  evidence: Evidence[]
  functions: string[]
  reason: string
}
export type Report = {
  target: string
  findings: Finding[]
  coverage: Coverage[]
  input_tokens: number
  output_tokens: number
  seconds: number
  error: string
}
export type Bundle = { filename: string; source: string; report: Report }

// Mirrors src/cassandra_audit/claims.py
export type ClaimRow = {
  function: string
  verdict: string
  kind: string
  bug_classes: string[]
  said: string
  quotes: string[]
  matched_lines: number[]
}
export type ClaimResult = {
  functions: Record<string, string | null> // best verdict for each function, null if nothing was claimed
  rows: ClaimRow[]
  named: string[] // no claim, but the report has the name
  dropped: number
}
export type ClaimSample = { filename: string; source: string; report: string; notice: string; result: ClaimResult }
