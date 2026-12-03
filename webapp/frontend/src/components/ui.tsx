import { AlertTriangle, Ban, CheckCircle2, Copy, Loader2, XCircle } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import type { Execution, TurnStatus } from '../types'

export function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(' ')
}

export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cx('rounded-xl border border-slate-200 bg-white shadow-sm', className)}>{children}</div>
}

const STATUS_STYLE: Record<TurnStatus, { label: string; className: string; icon: ReactNode }> = {
  running: {
    label: 'Investigating',
    className: 'bg-indigo-50 text-indigo-700 ring-indigo-200',
    icon: <Loader2 className="size-3.5 animate-spin" />,
  },
  passed: {
    label: 'Verified',
    className: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
    icon: <CheckCircle2 className="size-3.5" />,
  },
  warning: {
    label: 'Needs review',
    className: 'bg-amber-50 text-amber-800 ring-amber-200',
    icon: <AlertTriangle className="size-3.5" />,
  },
  refused: { label: 'Refused', className: 'bg-slate-100 text-slate-700 ring-slate-200', icon: <Ban className="size-3.5" /> },
  error: { label: 'Error', className: 'bg-rose-50 text-rose-700 ring-rose-200', icon: <XCircle className="size-3.5" /> },
}

export function StatusBadge({ status }: { status: TurnStatus }) {
  const style = STATUS_STYLE[status]
  return (
    <span className={cx('inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1', style.className)}>
      {style.icon}
      {style.label}
    </span>
  )
}

export function Pill({ children, tone = 'slate' }: { children: ReactNode; tone?: 'slate' | 'green' | 'red' | 'amber' | 'indigo' }) {
  const tones = {
    slate: 'bg-slate-100 text-slate-600',
    green: 'bg-emerald-50 text-emerald-700',
    red: 'bg-rose-50 text-rose-700',
    amber: 'bg-amber-50 text-amber-800',
    indigo: 'bg-indigo-50 text-indigo-700',
  }
  return <span className={cx('inline-flex items-center rounded-md px-1.5 py-0.5 text-[11px] font-medium', tones[tone])}>{children}</span>
}

export function SqlBlock({ sql }: { sql: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className="group relative">
      <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3 pr-10 font-mono text-[12.5px] leading-relaxed whitespace-pre-wrap text-slate-100">
        {sql}
      </pre>
      <button
        type="button"
        onClick={() => {
          navigator.clipboard.writeText(sql)
          setCopied(true)
          setTimeout(() => setCopied(false), 1200)
        }}
        className="absolute top-2 right-2 rounded-md p-1.5 text-slate-400 opacity-0 transition group-hover:opacity-100 hover:bg-slate-700 hover:text-white"
        title="Copy SQL"
      >
        {copied ? <CheckCircle2 className="size-4" /> : <Copy className="size-4" />}
      </button>
    </div>
  )
}

function formatCell(value: unknown) {
  if (value === null || value === undefined) return <span className="text-slate-400 italic">null</span>
  if (typeof value === 'number') return Number.isInteger(value) ? value.toLocaleString() : value.toLocaleString(undefined, { maximumFractionDigits: 4 })
  return String(value)
}

export function ResultTable({ execution, maxRows = 20 }: { execution: Execution; maxRows?: number }) {
  if (execution.error) {
    return <div className="rounded-lg bg-rose-50 px-3 py-2 font-mono text-xs text-rose-700">{execution.error}</div>
  }
  const rows = execution.rows ?? []
  if (!rows.length) return <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-500">The query returned no rows.</div>
  const columns = execution.columns?.length ? execution.columns : Object.keys(rows[0])
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200">
      <table className="min-w-full text-sm">
        <thead className="bg-slate-50 text-left text-xs font-medium tracking-wide text-slate-500 uppercase">
          <tr>
            {columns.map((c) => (
              <th key={c} className="px-3 py-2">{c}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.slice(0, maxRows).map((row, i) => (
            <tr key={i} className="hover:bg-slate-50/60">
              {columns.map((c) => (
                <td key={c} className={cx('px-3 py-1.5', typeof row[c] === 'number' && 'text-right tabular-nums')}>
                  {formatCell(row[c])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {(execution.row_count ?? rows.length) > Math.min(rows.length, maxRows) && (
        <div className="border-t border-slate-100 bg-slate-50 px-3 py-1.5 text-xs text-slate-500">
          Showing {Math.min(rows.length, maxRows)} of {execution.row_count} rows
        </div>
      )}
    </div>
  )
}

export function Spinner({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-slate-500">
      <Loader2 className="size-4 animate-spin text-indigo-500" />
      {label}
    </div>
  )
}

export function pct(value: number | null | undefined, digits = 0) {
  return value === null || value === undefined ? '—' : `${(value * 100).toFixed(digits)}%`
}
