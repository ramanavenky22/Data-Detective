import { Bot, CheckCircle2, CircleSlash, Cpu, XCircle } from 'lucide-react'
import type { CriticVerdict, VerifierVerdict } from '../types'
import { cx } from './ui'

const CHECK_LABELS: Record<string, string> = {
  executes: 'Query executes',
  parse: 'Query parses',
  join_keys: 'Joins follow declared keys',
  required_filters: 'Required filters present',
  grouping: 'Grouping level matches question',
  join_fanout: 'Joins do not duplicate rows',
  filter_literal_domain: 'Filter values exist in data',
  result_sanity: 'Result is sane',
}

function Verdict({ flagged, pending }: { flagged?: boolean; pending?: boolean }) {
  if (pending) return <span className="text-xs text-slate-400">waiting…</span>
  return flagged ? (
    <span className="inline-flex items-center gap-1 text-xs font-semibold text-rose-600">
      <XCircle className="size-3.5" /> Flagged a problem
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-600">
      <CheckCircle2 className="size-3.5" /> No problem found
    </span>
  )
}

export function CriticPanel({ critic }: { critic?: CriticVerdict }) {
  return (
    <div className={cx('rounded-lg border p-3', critic?.flagged ? 'border-rose-200 bg-rose-50/40' : 'border-slate-200 bg-white')}>
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <Bot className="size-4 text-violet-500" /> LLM critic
        </div>
        <Verdict flagged={critic?.flagged} pending={!critic} />
      </div>
      {critic && (
        <div className="space-y-2 text-sm text-slate-700">
          <p>{critic.explanation}</p>
          {critic.issues.length > 0 && (
            <ul className="space-y-1.5">
              {critic.issues.map((issue, i) => (
                <li key={i} className="rounded-md bg-white/70 p-2 text-xs ring-1 ring-rose-100">
                  <div className="font-medium text-slate-800">{issue.description}</div>
                  {issue.evidence && <div className="mt-0.5 text-slate-500">{issue.evidence}</div>}
                </li>
              ))}
            </ul>
          )}
          {critic.confidence !== null && critic.confidence !== undefined && (
            <div className="text-xs text-slate-400">Self-reported confidence {Math.round(critic.confidence * 100)}%</div>
          )}
        </div>
      )}
    </div>
  )
}

export function VerifierPanel({ verifier, specUsed }: { verifier?: VerifierVerdict; specUsed?: boolean }) {
  return (
    <div className={cx('rounded-lg border p-3', verifier?.flagged ? 'border-rose-200 bg-rose-50/40' : 'border-slate-200 bg-white')}>
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <Cpu className="size-4 text-sky-500" /> Deterministic verifier
        </div>
        <Verdict flagged={verifier?.flagged} pending={!verifier} />
      </div>
      {verifier && (
        <ul className="space-y-1">
          {verifier.checks.map((check) => (
            <li key={check.name} className="flex items-start gap-2 text-xs">
              {check.status === 'pass' && <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-emerald-500" />}
              {check.status === 'fail' && <XCircle className="mt-0.5 size-3.5 shrink-0 text-rose-500" />}
              {check.status === 'skip' && <CircleSlash className="mt-0.5 size-3.5 shrink-0 text-slate-300" />}
              <div className={cx(check.status === 'skip' && 'text-slate-400')}>
                <span className="font-medium text-slate-700">{CHECK_LABELS[check.name] ?? check.name}</span>
                {check.status !== 'pass' && <span className="text-slate-500"> — {check.evidence}</span>}
              </div>
            </li>
          ))}
        </ul>
      )}
      {verifier && specUsed === false && (
        <p className="mt-2 text-[11px] text-slate-400">
          Question-specific checks (required filters, grouping) only run for benchmark questions.
        </p>
      )}
    </div>
  )
}
