import type { AgentEvent, DatabaseInfo, ModelInfo, Report, Session, SessionSummary } from './types'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init)
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(body.detail ?? `${response.status} ${response.statusText}`)
  }
  return response.json() as Promise<T>
}

export const api = {
  models: () => request<ModelInfo[]>('/api/models'),
  database: () => request<DatabaseInfo>('/api/database'),
  report: () => request<Report>('/api/report'),
  sessions: () => request<SessionSummary[]>('/api/sessions'),
  session: (id: string) => request<Session>(`/api/sessions/${id}`),
  createSession: () => request<Session>('/api/sessions', { method: 'POST' }),
  deleteSession: (id: string) => request<{ ok: boolean }>(`/api/sessions/${id}`, { method: 'DELETE' }),
  turnLog: (sessionId: string, turnId: string) =>
    request<Record<string, unknown>>(`/api/sessions/${sessionId}/turns/${turnId}/log`),
}

export interface AskOptions {
  question: string
  model: string
  max_repairs: number
  verifier_in_loop: boolean
}

/** POST a question and invoke onEvent for each server-sent event until the run finishes. */
export async function ask(sessionId: string, options: AskOptions, onEvent: (event: AgentEvent) => void) {
  const response = await fetch(`/api/sessions/${sessionId}/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(options),
  })
  if (!response.ok || !response.body) {
    const body = await response.json().catch(() => ({}))
    throw new Error(body.detail ?? `${response.status} ${response.statusText}`)
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value
    let boundary
    while ((boundary = buffer.indexOf('\n\n')) !== -1) {
      const chunk = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      const data = chunk
        .split('\n')
        .filter((line) => line.startsWith('data: '))
        .map((line) => line.slice(6))
        .join('\n')
      if (data) onEvent(JSON.parse(data) as AgentEvent)
    }
  }
}
