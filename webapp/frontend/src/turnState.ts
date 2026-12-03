import type { AgentEvent, RoundView, SavedTurn, TurnView } from './types'

function withRound(turn: TurnView, index: number, update: (round: RoundView) => RoundView): TurnView {
  const rounds = [...turn.rounds]
  while (rounds.length <= index) rounds.push({ index: rounds.length, toolCalls: [] })
  rounds[index] = update(rounds[index])
  return { ...turn, rounds }
}

export function newTurn(question: string, model: string): TurnView {
  return { question, model, status: 'running', stage: 'starting', rounds: [] }
}

/** Fold one streamed agent event into the live view of a turn. */
export function applyEvent(turn: TurnView, event: AgentEvent): TurnView {
  switch (event.type) {
    case 'stage':
      return { ...turn, stage: event.stage }
    case 'plan':
      return { ...turn, plan: event.plan }
    case 'tool_call': {
      const { type: _type, ...call } = event
      return withRound(turn, call.round ?? 0, (r) => ({ ...r, toolCalls: [...r.toolCalls, call] }))
    }
    case 'submission':
      return withRound(turn, event.round, (r) => ({
        ...r,
        sql: event.sql,
        answer: event.answer,
        reasoning: event.reasoning,
        execution: event.execution,
      }))
    case 'critic': {
      const { type: _type, round, ...critic } = event
      return withRound(turn, round, (r) => ({ ...r, critic }))
    }
    case 'verifier':
      return withRound(turn, event.round, (r) => ({
        ...r,
        verifier: { flagged: event.flagged, checks: event.checks },
      }))
    case 'repair_request':
      return withRound(turn, event.round, (r) => ({ ...r, repairIssues: event.issues }))
    case 'refused':
      return { ...turn, status: 'refused', reason: event.reason }
    case 'done':
      return savedToView(event.turn)
  }
}

/** Convert a stored turn into the same view model used while streaming. */
export function savedToView(saved: SavedTurn): TurnView {
  const last = saved.rounds.length - 1
  return {
    id: saved.id,
    question: saved.question,
    model: saved.model,
    status: saved.status,
    plan: saved.plan ?? undefined,
    reason: saved.reason,
    error: saved.error,
    totals: saved.totals,
    verifierSpecUsed: saved.verifier_spec_used,
    settings: saved.settings,
    rounds: saved.rounds.map((r, i) => ({
      index: r.index,
      toolCalls: saved.trace.filter((t) => (t.round ?? 0) === r.index),
      sql: r.sql,
      answer: r.answer,
      execution: i === last ? (saved.execution ?? undefined) : undefined,
      critic: r.critic,
      verifier: r.verifier,
      repairIssues: r.repair_issues?.length && i < last ? r.repair_issues : undefined,
    })),
  }
}
