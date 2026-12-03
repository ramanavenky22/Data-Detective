import { useEffect, useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, LabelList, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { Card, Pill, Spinner, cx, pct } from '../components/ui'
import type { Report } from '../types'

const MODE_LABELS: Record<string, string> = {
  direct: 'Direct (no tools)',
  tool_using: 'Tool-using agent',
  self_critique_revised: 'After self-critique',
  agent_repair: 'Critic repair loop',
  agent_repair_verifier: 'Critic + verifier loop',
}

const METHOD_LABELS: Record<string, string> = {
  execution_success: 'Did it run?',
  static_checks: 'Verifier: static checks',
  execution_checks: 'Verifier: execution checks',
  full_verifier: 'Deterministic verifier',
  critique_given: 'LLM critic',
  critique_given_tools: 'LLM critic + tools',
  critique_given_evidence: 'LLM critic + verifier evidence',
  critique_given_plain: 'LLM critic, no checklist',
  self_critique: 'LLM self-critique',
}

const MODEL_COLORS = ['#6366f1', '#0ea5e9', '#f59e0b', '#10b981', '#ec4899']

function Section({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3">
      <div>
        <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
        {subtitle && <p className="text-sm text-slate-500">{subtitle}</p>}
      </div>
      {children}
    </section>
  )
}

function Stat({ label, value, detail }: { label: string; value: string; detail: string }) {
  return (
    <Card className="p-4">
      <div className="text-xs font-medium text-slate-500">{label}</div>
      <div className="mt-1 text-2xl font-semibold tracking-tight tabular-nums">{value}</div>
      <div className="mt-1 text-xs text-slate-500">{detail}</div>
    </Card>
  )
}

type Cell = 'caught' | 'missed' | 'false_alarm' | 'ok'

function cellKind(expected: boolean, flagged: boolean | undefined): Cell | null {
  if (flagged === undefined) return null
  if (expected) return flagged ? 'caught' : 'missed'
  return flagged ? 'false_alarm' : 'ok'
}

const CELL_STYLE: Record<Cell, string> = {
  caught: 'bg-emerald-100 text-emerald-800',
  missed: 'bg-rose-100 text-rose-800',
  false_alarm: 'bg-amber-100 text-amber-800',
  ok: 'bg-slate-50 text-slate-400',
}
const CELL_TEXT: Record<Cell, string> = { caught: 'caught', missed: 'missed', false_alarm: 'false alarm', ok: '—' }

export default function Evaluation() {
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.report().then(setReport).catch((e) => setError(e.message))
  }, [])

  const derived = useMemo(() => {
    if (!report) return null
    const models = report.models.map((m) => m.name)
    const generationModes = [...new Set(report.generation.map((g) => g.mode))]
    const accuracyData = generationModes.map((mode) => {
      const row: Record<string, string | number> = { mode: MODE_LABELS[mode] ?? mode }
      for (const g of report.generation.filter((g) => g.mode === mode)) row[g.model] = Math.round(g.accuracy * 100)
      return row
    })

    const fullCritics = report.detection_given.filter((d) => d.model && d.method === 'critique_given' && d.n_cases >= 20)
    const detectionRows = [
      ...report.detection_given.filter((d) => !d.model && d.method !== 'execution_success'),
      ...report.detection_given.filter((d) => d.model && d.n_cases >= 20),
    ]
    const detectionData = detectionRows.map((d) => ({
      name: `${d.model ? `${d.model}: ` : ''}${METHOD_LABELS[d.method] ?? d.method}`,
      detection: Math.round((d.detection_rate ?? 0) * 100),
      falsePositive: Math.round((d.false_positive_rate ?? 0) * 100),
    }))

    const matrixColumns = [
      { key: 'full_verifier', label: 'Deterministic verifier' },
      ...fullCritics.map((c) => ({ key: `${c.model}/critique_given`, label: `${c.model} critic` })),
      ...fullCritics.map((c) => ({ key: `combined:${c.model}`, label: `Verifier + ${c.model} critic` })),
    ]
    const matrix = Object.entries(report.given_matrix).map(([caseId, entry]) => {
      const flags: Record<string, boolean | undefined> = { ...entry.flags }
      for (const c of fullCritics) {
        const critic = entry.flags[`${c.model}/critique_given`]
        flags[`combined:${c.model}`] = critic === undefined ? undefined : critic || entry.flags.full_verifier
      }
      return { caseId, ...entry, flags }
    })
    const columnTotals = matrixColumns.map((col) => {
      const positives = matrix.filter((m) => m.expected_detection)
      const negatives = matrix.filter((m) => !m.expected_detection)
      return {
        caught: positives.filter((m) => m.flags[col.key]).length,
        positives: positives.length,
        falseAlarms: negatives.filter((m) => m.flags[col.key]).length,
        negatives: negatives.length,
      }
    })

    const verifier = report.detection_given.find((d) => !d.model && d.method === 'full_verifier')
    const bestCritic = [...fullCritics].sort((a, b) => b.tp - a.tp)[0]
    const bestCombined = fullCritics.length
      ? Math.max(...fullCritics.map((c) => columnTotals[matrixColumns.findIndex((m) => m.key === `combined:${c.model}`)].caught))
      : null
    return { models, accuracyData, detectionData, matrix, matrixColumns, columnTotals, verifier, bestCritic, bestCombined }
  }, [report])

  if (error) return <div className="p-8 text-sm text-rose-600">{error}</div>
  if (!report || !derived) return <div className="p-8"><Spinner label="Loading evaluation report…" /></div>

  const { models, accuracyData, detectionData, matrix, matrixColumns, columnTotals, verifier, bestCritic, bestCombined } = derived
  const positives = matrix.filter((m) => m.expected_detection).length

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl space-y-10 px-6 py-8">
        <header>
          <h1 className="text-2xl font-semibold tracking-tight">Evaluation</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">
            Can deterministic, execution-grounded verification catch semantic SQL errors more reliably than LLM self-critique?
            All models run on the same benchmark ({matrix.length} cases: {positives} with a planted error, {matrix.length - positives}{' '}
            correct controls). Report generated {new Date(report.generated_at).toLocaleString()}.
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {report.models.map((m) => (
              <Pill key={m.name} tone={m.open_source ? 'green' : 'indigo'}>
                {m.name} · {m.open_source ? 'open-source' : 'closed'}
              </Pill>
            ))}
          </div>
        </header>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {verifier && (
            <Stat label="Deterministic verifier" value={`${verifier.tp}/${verifier.tp + verifier.fn}`} detail={`planted errors caught, ${verifier.fp} false alarms`} />
          )}
          {bestCritic && (
            <Stat label={`Best LLM critic (${bestCritic.model})`} value={`${bestCritic.tp}/${bestCritic.tp + bestCritic.fn}`} detail={`planted errors caught, ${bestCritic.fp} false alarms`} />
          )}
          {bestCombined !== null && <Stat label="Verifier + critic combined" value={`${bestCombined}/${positives}`} detail="flag if either one flags" />}
          {verifier && <Stat label="“Did it run?” baseline" value={`0/${positives}`} detail="every buggy query executes successfully" />}
        </div>

        <Section title="Answer accuracy by pipeline stage" subtitle="Share of benchmark questions answered correctly (result matches the trusted query).">
          <Card className="p-4">
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={accuracyData} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                <XAxis dataKey="mode" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fontSize: 12, fill: '#64748b' }} />
                <Tooltip formatter={(v) => `${v}%`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                {models.map((m, i) => (
                  <Bar key={m} dataKey={m} fill={MODEL_COLORS[i % MODEL_COLORS.length]} radius={[4, 4, 0, 0]} minPointSize={2}>
                    <LabelList dataKey={m} position="top" formatter={(v) => (typeof v === 'number' ? `${v}%` : '')} className="fill-slate-500 text-xs" />
                  </Bar>
                ))}
              </BarChart>
            </ResponsiveContainer>
          </Card>
        </Section>

        <Section title="Catching planted errors" subtitle="Each method judges the same hand-written queries. Higher detection and lower false-positive rate are better.">
          <Card className="p-4">
            <ResponsiveContainer width="100%" height={Math.max(220, detectionData.length * 46)}>
              <BarChart data={detectionData} layout="vertical" margin={{ top: 0, right: 30, left: 10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e2e8f0" />
                <XAxis type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fontSize: 12, fill: '#64748b' }} />
                <YAxis type="category" dataKey="name" width={260} tick={{ fontSize: 12, fill: '#334155' }} />
                <Tooltip formatter={(v) => `${v}%`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="detection" name="Error-detection rate" fill="#6366f1" radius={[0, 4, 4, 0]} />
                <Bar dataKey="falsePositive" name="False-positive rate" fill="#f97316" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </Card>
        </Section>

        <Section title="Who caught what" subtitle="Per benchmark case. The critic and the verifier miss different errors, so combining them catches more.">
          <Card className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                <tr>
                  <th className="px-3 py-2">Case</th>
                  <th className="px-3 py-2">Planted error</th>
                  {matrixColumns.map((c) => (
                    <th key={c.key} className="px-3 py-2 text-center">{c.label}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {matrix.map((row) => (
                  <tr key={row.caseId}>
                    <td className="px-3 py-1.5 font-mono text-xs text-slate-600">{row.caseId.replace(/^case_/, '')}</td>
                    <td className="px-3 py-1.5 text-xs">
                      {row.expected_detection ? row.error_type.replace(/_/g, ' ') : <span className="text-slate-400">none (correct query)</span>}
                    </td>
                    {matrixColumns.map((c) => {
                      const kind = cellKind(row.expected_detection, row.flags[c.key])
                      return (
                        <td key={c.key} className="px-2 py-1 text-center">
                          {kind && <span className={cx('inline-block min-w-16 rounded px-1.5 py-0.5 text-[11px] font-medium', CELL_STYLE[kind])}>{CELL_TEXT[kind]}</span>}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
              <tfoot className="bg-slate-50 text-xs font-medium text-slate-600">
                <tr>
                  <td className="px-3 py-2" colSpan={2}>Caught · false alarms</td>
                  {columnTotals.map((t, i) => (
                    <td key={i} className="px-3 py-2 text-center tabular-nums">
                      {t.caught}/{t.positives} · {t.falseAlarms}/{t.negatives}
                    </td>
                  ))}
                </tr>
              </tfoot>
            </table>
          </Card>
        </Section>

        {report.detection_own.length > 0 && (
          <Section title="Judging the model's own answers" subtitle="On each model's tool-using SQL: does self-critique or the verifier flag the wrong answers?">
            <Card className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Model</th>
                    <th className="px-3 py-2">Method</th>
                    <th className="px-3 py-2 text-right">Wrong answers caught</th>
                    <th className="px-3 py-2 text-right">Correct answers flagged</th>
                    <th className="px-3 py-2 text-right">Accuracy of accepted answers</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {report.detection_own
                    .filter((d) => d.method !== 'static_checks' && d.method !== 'execution_checks')
                    .map((d) => (
                      <tr key={`${d.model}-${d.method}`}>
                        <td className="px-3 py-1.5">{d.model}</td>
                        <td className="px-3 py-1.5">{METHOD_LABELS[d.method] ?? d.method}</td>
                        <td className="px-3 py-1.5 text-right tabular-nums">{d.tp}/{d.tp + d.fn}</td>
                        <td className="px-3 py-1.5 text-right tabular-nums">{d.fp}/{d.fp + d.tn}</td>
                        <td className="px-3 py-1.5 text-right tabular-nums">{pct(d.accepted_answer_accuracy)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </Card>
          </Section>
        )}

        <Section title="Cost and latency" subtitle="Per model and mode, over the benchmark run. Costs are estimates from list prices; the local model is free.">
          <Card className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                <tr>
                  <th className="px-3 py-2">Model</th>
                  <th className="px-3 py-2">Mode</th>
                  <th className="px-3 py-2 text-right">Cases</th>
                  <th className="px-3 py-2 text-right">LLM calls</th>
                  <th className="px-3 py-2 text-right">Tokens</th>
                  <th className="px-3 py-2 text-right">Cost</th>
                  <th className="px-3 py-2 text-right">Mean time / case</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {report.cost_latency
                  .filter((c) => c.cases >= 13)
                  .map((c) => (
                    <tr key={`${c.model}-${c.mode}`}>
                      <td className="px-3 py-1.5">{c.model}</td>
                      <td className="px-3 py-1.5">{MODE_LABELS[c.mode] ?? METHOD_LABELS[c.mode] ?? c.mode}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">{c.cases}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">{c.llm_calls}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">{(c.prompt_tokens + c.completion_tokens).toLocaleString()}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">${c.cost_usd.toFixed(3)}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">{c.mean_wall_time_ms ? `${(c.mean_wall_time_ms / 1000).toFixed(1)}s` : '—'}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </Card>
        </Section>
      </div>
    </div>
  )
}
