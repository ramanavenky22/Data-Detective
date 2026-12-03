export type Row = Record<string, string | number | boolean | null>

export interface Execution {
  columns?: string[]
  rows?: Row[]
  row_count?: number
  truncated?: boolean
  error?: string
}

export interface ToolCall {
  tool: string
  arguments: Record<string, unknown>
  result: Record<string, unknown>
  latency_ms: number
  round?: number
}

export interface Issue {
  description?: string
  evidence?: string
  source?: string
}

export interface CriticVerdict {
  flagged: boolean
  verdict?: string
  issues: Issue[]
  explanation: string
  confidence: number | null
}

export interface Check {
  name: string
  kind: string
  status: 'pass' | 'fail' | 'skip'
  evidence: string
}

export interface VerifierVerdict {
  flagged: boolean
  checks: Check[]
}

export interface RoundView {
  index: number
  toolCalls: ToolCall[]
  sql?: string
  answer?: string
  reasoning?: string
  execution?: Execution
  critic?: CriticVerdict
  verifier?: VerifierVerdict
  repairIssues?: Issue[]
}

export type TurnStatus = 'running' | 'passed' | 'warning' | 'refused' | 'error'

export interface Totals {
  llm_calls: number
  prompt_tokens: number
  completion_tokens: number
  cost_usd: number
  wall_time_ms: number
}

export interface TurnView {
  id?: string
  question: string
  model: string
  status: TurnStatus
  stage?: string
  plan?: string[]
  rounds: RoundView[]
  reason?: string | null
  error?: string | null
  totals?: Totals
  verifierSpecUsed?: boolean
  settings?: { max_repairs: number; verifier_in_loop: boolean }
}

export interface SavedTurn {
  id: string
  created_at: string
  question: string
  model: string
  status: Exclude<TurnStatus, 'running'>
  error: string | null
  reason: string | null
  plan: string[] | null
  sql: string | null
  answer: string | null
  execution: Execution | null
  rounds: {
    index: number
    sql: string
    answer: string
    critic: CriticVerdict
    verifier: VerifierVerdict
    repair_issues: Issue[]
  }[]
  trace: ToolCall[]
  verifier_spec_used: boolean
  settings: { max_repairs: number; verifier_in_loop: boolean }
  totals: Totals
}

export interface Session {
  id: string
  title: string
  created_at: string
  turns: SavedTurn[]
}

export interface SessionSummary {
  id: string
  title: string
  created_at: string
  turns: number
}

export interface ModelInfo {
  name: string
  model_id: string
  open_source: boolean
  local: boolean
  available: boolean
}

export interface DatabaseInfo {
  tables: { name: string; rows: number; columns: { name: string; type: string }[] }[]
  example_questions: string[]
}

export type AgentEvent =
  | { type: 'stage'; stage: string; round?: number }
  | { type: 'plan'; plan: string[] }
  | ({ type: 'tool_call' } & ToolCall)
  | { type: 'submission'; round: number; sql: string; answer: string; reasoning: string; execution: Execution }
  | ({ type: 'critic'; round: number } & CriticVerdict)
  | { type: 'verifier'; round: number; flagged: boolean; checks: Check[] }
  | { type: 'repair_request'; round: number; issues: Issue[] }
  | { type: 'refused'; reason: string }
  | { type: 'done'; turn: SavedTurn }

export interface Metrics {
  n_cases: number
  tp: number
  fn: number
  fp: number
  tn: number
  detection_rate: number | null
  false_positive_rate: number | null
  precision: number | null
  accuracy: number | null
  accepted_answer_accuracy: number | null
  detection_by_error_type: Record<string, number | null>
}

export interface Report {
  generated_at: string
  models: { name: string; model_id: string; open_source: boolean }[]
  generation: { model: string; mode: string; correct: number; total: number; accuracy: number }[]
  detection_own: ({ model: string; method: string } & Metrics)[]
  detection_given: ({ model: string | null; method: string } & Metrics)[]
  given_matrix: Record<string, { error_type: string; expected_detection: boolean; flags: Record<string, boolean> }>
  repair: { model: string; mode: string; correct: number; total: number; accuracy: number; final_warning: Metrics | null }[]
  cost_latency: {
    model: string
    mode: string
    cases: number
    failures: number
    llm_calls: number
    prompt_tokens: number
    completion_tokens: number
    cost_usd: number
    mean_wall_time_ms: number | null
  }[]
}
