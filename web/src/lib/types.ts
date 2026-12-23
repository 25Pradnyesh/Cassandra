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
