import { ChevronDown, ChevronRight, Database, FileJson, ListChecks, RotateCcw, Search, Table2, Wrench } from 'lucide-react'
import { useState } from 'react'
import type { RoundView, ToolCall, TurnView } from '../types'
import { CriticPanel, VerifierPanel } from './Verdicts'
import { Card, Pill, ResultTable, Spinner, SqlBlock, StatusBadge, cx } from './ui'

const STAGE_LABELS: Record<string, string> = {
  starting: 'Starting…',
  scope_check: 'Checking the question is answerable from this database…',
  planner: 'Planner is writing an analysis plan…',
  executor: 'Executor is exploring the data and writing SQL…',
  critic: 'Critic and verifier are checking the answer…',
}

const TOOL_ICONS: Record<string, typeof Search> = { run_sql: Database, inspect_table: Table2, get_schema: ListChecks }

function ToolCallRow({ call }: { call: ToolCall }) {
  const [open, setOpen] = useState(false)
  const Icon = TOOL_ICONS[call.tool] ?? Wrench
  const query = typeof call.arguments.query === 'string' ? call.arguments.query : null
  const table = typeof call.arguments.table_name === 'string' ? call.arguments.table_name : null
  const error = typeof call.result.error === 'string' ? call.result.error : null
  const rowCount = typeof call.result.row_count === 'number' ? call.result.row_count : null
  return (
    <li className="rounded-md border border-slate-100 bg-slate-50/60">
      <button type="button" onClick={() => setOpen(!open)} className="flex w-full items-center gap-2 px-2.5 py-1.5 text-left text-xs">
        {open ? <ChevronDown className="size-3.5 text-slate-400" /> : <ChevronRight className="size-3.5 text-slate-400" />}
        <Icon className="size-3.5 text-slate-500" />
        <span className="font-mono font-medium text-slate-700">{call.tool}</span>
        <span className="truncate font-mono text-slate-500">{query ?? table ?? ''}</span>
        <span className="ml-auto shrink-0">
          {error ? <Pill tone="red">error</Pill> : rowCount !== null ? <Pill>{rowCount} rows</Pill> : null}
        </span>
      </button>
      {open && (
        <div className="space-y-2 border-t border-slate-100 p-2.5">
          {query && <SqlBlock sql={query} />}
          {call.tool === 'run_sql' && !error ? (
            <ResultTable execution={call.result as never} maxRows={10} />
          ) : (
            <pre className="max-h-64 overflow-auto rounded bg-white p-2 font-mono text-[11px] text-slate-600 ring-1 ring-slate-100">
              {JSON.stringify(call.result, null, 2)}
            </pre>
          )}
        </div>
      )}
    </li>
  )
}

function RoundTrace({ round, isLast, specUsed }: { round: RoundView; isLast: boolean; specUsed?: boolean }) {
  return (
    <div className="space-y-2">
      <div className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
        {round.index === 0 ? 'Executor' : `Executor — repair round ${round.index}`}
      </div>
      {round.toolCalls.length > 0 && (
        <ul className="space-y-1">
          {round.toolCalls.map((call, i) => (
            <ToolCallRow key={i} call={call} />
          ))}
        </ul>
      )}
      {!isLast && round.sql && (
        <div className="space-y-2 rounded-lg border border-dashed border-slate-200 p-2.5">
          <div className="text-xs font-medium text-slate-500">Submitted (later revised)</div>
          <SqlBlock sql={round.sql} />
          <div className="grid gap-2 md:grid-cols-2">
            <CriticPanel critic={round.critic} />
            <VerifierPanel verifier={round.verifier} specUsed={specUsed} />
          </div>
        </div>
      )}
      {round.repairIssues && round.repairIssues.length > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
          <div className="mb-1 flex items-center gap-1.5 font-semibold">
            <RotateCcw className="size-3.5" /> Fix requested — sent back to the executor
          </div>
          <ul className="list-disc space-y-0.5 pl-5">
            {round.repairIssues.map((issue, i) => (
              <li key={i}>
                <span className="font-medium">{issue.source === 'verifier' ? 'Verifier' : 'Critic'}:</span> {issue.description}
                {issue.evidence && <span className="text-amber-700"> ({issue.evidence})</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export function TurnCard({ turn, sessionId }: { turn: TurnView; sessionId?: string }) {
  const running = turn.status === 'running'
  const [traceOpen, setTraceOpen] = useState(false)
  const final = turn.rounds.length ? turn.rounds[turn.rounds.length - 1] : undefined
  const showTrace = running || traceOpen
  const toolCallCount = turn.rounds.reduce((n, r) => n + r.toolCalls.length, 0)

  return (
    <div className="space-y-3">
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-indigo-600 px-4 py-2.5 text-sm text-white shadow-sm">{turn.question}</div>
      </div>

      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-4 py-2.5">
          <StatusBadge status={turn.status} />
          <Pill tone="indigo">{turn.model}</Pill>
          {turn.rounds.length > 1 && <Pill tone="amber">{turn.rounds.length - 1} repair round{turn.rounds.length > 2 ? 's' : ''}</Pill>}
          {running && <div className="ml-auto"><Spinner label={STAGE_LABELS[turn.stage ?? ''] ?? 'Working…'} /></div>}
        </div>

        <div className="space-y-4 p-4">
          {turn.status === 'refused' && (
            <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700">{turn.reason}</div>
          )}
          {turn.status === 'error' && (
            <div className="rounded-lg bg-rose-50 p-3 font-mono text-xs text-rose-700">{turn.error}</div>
          )}

          {final?.sql !== undefined && (!running || final.critic) && (
            <>
              {final.answer && <p className="text-[15px] leading-relaxed whitespace-pre-wrap text-slate-800">{final.answer}</p>}
              {final.execution && <ResultTable execution={final.execution} />}
              {final.sql && <SqlBlock sql={final.sql} />}
              <div className="grid gap-3 md:grid-cols-2">
                <CriticPanel critic={final.critic} />
                <VerifierPanel verifier={final.verifier} specUsed={turn.verifierSpecUsed} />
              </div>
            </>
          )}

          {turn.status !== 'refused' && (turn.plan || turn.rounds.length > 0) && (
            <div className="rounded-lg border border-slate-200">
              <button
                type="button"
                onClick={() => setTraceOpen(!traceOpen)}
                disabled={running}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm font-medium text-slate-700"
              >
                {showTrace ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
                Investigation trace
                <span className="text-xs font-normal text-slate-400">
                  plan · {toolCallCount} tool call{toolCallCount === 1 ? '' : 's'}
                </span>
              </button>
              {showTrace && (
                <div className="space-y-4 border-t border-slate-100 p-3">
                  {turn.plan && (
                    <div>
                      <div className="mb-1 text-xs font-semibold tracking-wide text-slate-500 uppercase">Planner</div>
                      <ol className="list-decimal space-y-0.5 pl-5 text-sm text-slate-700">
                        {turn.plan.map((step, i) => (
                          <li key={i}>{step}</li>
                        ))}
                      </ol>
                    </div>
                  )}
                  {turn.rounds.map((round, i) => (
                    <RoundTrace key={round.index} round={round} isLast={i === turn.rounds.length - 1} specUsed={turn.verifierSpecUsed} />
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {turn.totals && (
          <div className={cx('flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-slate-100 bg-slate-50/70 px-4 py-2 text-xs text-slate-500')}>
            <span>{turn.totals.llm_calls} LLM calls</span>
            <span>{(turn.totals.prompt_tokens + turn.totals.completion_tokens).toLocaleString()} tokens</span>
            <span>${turn.totals.cost_usd.toFixed(4)}</span>
            <span>{(turn.totals.wall_time_ms / 1000).toFixed(1)}s</span>
            {sessionId && turn.id && (
              <a
                href={`/api/sessions/${sessionId}/turns/${turn.id}/log`}
                target="_blank"
                rel="noreferrer"
                className="ml-auto inline-flex items-center gap-1 text-indigo-600 hover:underline"
              >
                <FileJson className="size-3.5" /> Raw log
              </a>
            )}
          </div>
        )}
      </Card>
    </div>
  )
}
