import { useEffect, useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, LabelList, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { Card, Pill, Spinner, cx } from '../components/ui'
import type { Counts, Report } from '../types'

const MODEL_LABELS: Record<string, string> = {
  'nim-step-5': 'Step-5',
  'nim-nemotron-lightning-30b': 'Nemotron 30B',
  'nim-laguna-xs': 'Laguna XS',
}
const label = (model: string) => MODEL_LABELS[model] ?? model

const SOURCE_LABELS: Record<string, string> = {
  direct: 'Direct, schema only',
  tool_using: 'Tool-using agent',
  self_critique_revised: 'Self-critique revision',
  verify_repair: 'Verify, then repair',
}

const VARIANT_LABELS: Record<string, string> = {
  critique_given: 'checklist',
  critique_given_plain: 'plain prompt',
  critique_given_tools: 'with tools',
  critique_given_evidence: 'with verifier evidence',
}
const VARIANTS = Object.keys(VARIANT_LABELS)

const MODE_LABELS: Record<string, string> = {
  ...SOURCE_LABELS,
  self_critique: 'Self-critique',
  ...Object.fromEntries(VARIANTS.map((v) => [v, `Critic, ${VARIANT_LABELS[v]}`])),
}

const MODEL_COLORS = ['#6366f1', '#0ea5e9', '#f59e0b']

const ratio = (a: number, b: number) => `${a}/${b}`
const rate = (a: number, b: number) => (b ? `${Math.round((100 * a) / b)}%` : 'n/a')
const caught = (c: Counts) => ratio(c.tp, c.tp + c.fn)
const falseAlarms = (c: Counts) => ratio(c.fp, c.fp + c.tn)

function Section({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3">
      <div>
        <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
        {subtitle && <p className="max-w-4xl text-sm text-slate-500">{subtitle}</p>}
      </div>
      {children}
    </section>
  )
}

function Stat({ label, value, detail, tone }: { label: string; value: string; detail: string; tone?: 'amber' }) {
  return (
    <Card className={cx('p-4', tone === 'amber' && 'border-amber-200 bg-amber-50/40')}>
      <div className="text-xs font-medium text-slate-500">{label}</div>
      <div className="mt-1 text-2xl font-semibold tracking-tight tabular-nums">{value}</div>
      <div className="mt-1 text-xs text-slate-500">{detail}</div>
    </Card>
  )
}

function Table({ head, children }: { head: React.ReactNode[]; children: React.ReactNode }) {
  return (
    <Card className="overflow-x-auto">
      <table className="min-w-full text-sm">
        <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
          <tr>
            {head.map((h, i) => (
              <th key={i} className={cx('px-3 py-2', i > 0 && 'text-right')}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 tabular-nums">{children}</tbody>
      </table>
    </Card>
  )
}

function Row({ cells, muted }: { cells: React.ReactNode[]; muted?: boolean }) {
  return (
    <tr className={cx(muted && 'text-slate-500')}>
      {cells.map((c, i) => (
        <td key={i} className={cx('px-3 py-1.5', i > 0 && 'text-right')}>{c}</td>
      ))}
    </tr>
  )
}

export default function Evaluation() {
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.report().then(setReport).catch((e) => setError(e.message))
  }, [])

  const derived = useMemo(() => {
    if (!report) return null
    const models = report.per_model.map((m) => m.model)
    const accuracyData = Object.keys(SOURCE_LABELS).map((source) => {
      const row: Record<string, string | number> = { source: SOURCE_LABELS[source] }
      for (const m of report.per_model) {
        const a = m.answer_accuracy[source]
        if (a) row[label(m.model)] = Math.round(a.accuracy * 100)
      }
      return row
    })
    const own = { wrong: 0, verifier: 0, verifierFalse: 0, critique: 0, critiqueFalse: 0, correct: 0 }
    for (const m of report.per_model) {
      const v = m.detection.verifier
      const s = m.detection.self_critique
      own.wrong += v.wrong_answers
      own.correct += v.n - v.wrong_answers
      own.verifier += v.detected
      own.verifierFalse += v.false_alarms
      own.critique += s.detected
      own.critiqueFalse += s.false_alarms
    }
    const v3Critics = report.critics_by_split.filter((c) => c.splits.v3)
    const bestV3 = [...v3Critics].sort((a, b) => b.splits.v3.tp - a.splits.v3.tp || a.splits.v3.fp - b.splits.v3.fp)[0]
    return { models, accuracyData, own, bestV3 }
  }, [report])

  if (error) return <div className="p-8 text-sm text-rose-600">{error}</div>
  if (!report || !derived) return <div className="p-8"><Spinner label="Loading evaluation results…" /></div>

  const { models, accuracyData, own, bestV3 } = derived
  const { verifier } = report
  const v3 = verifier.by_split.v3
  const inSample = ['v1', 'v2'].map((s) => verifier.by_split[s]).reduce(
    (a, c) => ({ tp: a.tp + c.tp, fn: a.fn + c.fn, fp: a.fp + c.fp, tn: a.tn + c.tn }),
    { tp: 0, fn: 0, fp: 0, tn: 0 },
  )

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl space-y-10 px-6 py-8">
        <header>
          <h1 className="text-2xl font-semibold tracking-tight">Evaluation</h1>
          <p className="mt-1 max-w-4xl text-sm text-slate-500">
            Can a deterministic verifier that runs the SQL catch queries that execute fine but answer the wrong question, better than an LLM
            checking its own work? 83 hand-written cases (50 with one planted bug, 33 correct rewrites) and 57 distinct questions, run on three
            models. Every number below is read from the committed result files.
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {report.models.map((m) => (
              <Pill key={m.name} tone={m.open_source ? 'green' : 'indigo'}>
                {label(m.name)} · {m.open_source ? 'open weights' : 'licence not verified as open'}
              </Pill>
            ))}
          </div>
        </header>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Stat label="Verifier, held-out v3, first run" value={caught(verifier.frozen_v3)} detail={`bugs caught; ${falseAlarms(verifier.frozen_v3)} correct queries flagged. The only clean held-out number.`} />
          <Stat label="Verifier, v3 after fixes" value={caught(v3)} detail={`bugs caught; ${falseAlarms(v3)} flagged. Fixes were made after seeing v3.`} tone="amber" />
          {bestV3 && (
            <Stat label={`Best LLM critic on v3 (${label(bestV3.model)})`} value={caught(bestV3.splits.v3)} detail={`bugs caught; ${falseAlarms(bestV3.splits.v3)} flagged (${VARIANT_LABELS[bestV3.variant]})`} />
          )}
          <Stat label="Own answers: verifier vs. self-critique" value={`${own.verifier} vs ${own.critique}`} detail={`of ${own.wrong} wrong answers caught; false alarms ${own.verifierFalse} vs ${own.critiqueFalse} of ${own.correct}`} />
        </div>

        <Section
          title="Held-out test: reviewing given queries (v3)"
          subtitle="The 28 v3 cases were written by a teammate who had not seen the verifier's checks. The verifier's first run on them is kept as a frozen snapshot; the later row includes general fixes made after seeing v3, so it is not a clean held-out number."
        >
          <Table head={['Method', 'Bugs caught (of 18)', 'Correct queries flagged (of 10)']}>
            <Row cells={[<span>Verifier, first run <span className="text-xs text-slate-400">(frozen, commit {report.frozen_commit})</span></span>, caught(verifier.frozen_v3), falseAlarms(verifier.frozen_v3)]} />
            <Row cells={[<span>Verifier, after fixes <span className="text-xs text-amber-600">(post-fix)</span></span>, caught(v3), falseAlarms(v3)]} />
            {models.map((model) =>
              VARIANTS.map((variant) => {
                const c = report.critics_by_split.find((x) => x.model === model && x.variant === variant)?.splits.v3
                return c ? <Row key={`${model}-${variant}`} cells={[`${label(model)} critic, ${VARIANT_LABELS[variant]}`, caught(c), falseAlarms(c)]} /> : null
              }),
            )}
            <Row muted cells={[<span>Verifier on v1 + v2 <span className="text-xs">(checks written after seeing these; not evidence)</span></span>, caught(inSample), falseAlarms(inSample)]} />
          </Table>
        </Section>

        <Section
          title="Checking the models' own answers"
          subtitle="The same tool-using SQL and the same labels for both judges. Step-5 answered every question correctly, so it gives the judges nothing to catch."
        >
          <Table head={['Model', 'Wrong answers', 'Verifier caught', 'Verifier false alarms', 'Self-critique caught', 'Self-critique false alarms', 'Verify-then-repair fixed / broke', 'Self-revision fixed / broke']}>
            {report.per_model.map((m) => {
              const v = m.detection.verifier
              const s = m.detection.self_critique
              const vr = m.repair.verify_repair
              const sr = m.repair.self_critique_revised
              return (
                <Row
                  key={m.model}
                  cells={[label(m.model), ratio(v.wrong_answers, v.n), v.detected, v.false_alarms, s.detected, s.false_alarms, `${vr.fixed} / ${vr.broken}`, `${sr.fixed} / ${sr.broken}`]}
                />
              )
            })}
          </Table>
        </Section>

        <Section title="Answer accuracy by how the SQL was produced" subtitle="Share of the 57 questions whose result matches the trusted query. Temperature 0, one run per model.">
          <Card className="p-4">
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={accuracyData} margin={{ top: 16, right: 10, left: -10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                <XAxis dataKey="source" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fontSize: 12, fill: '#64748b' }} />
                <Tooltip formatter={(v) => `${v}%`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                {models.map((m, i) => (
                  <Bar key={m} dataKey={label(m)} fill={MODEL_COLORS[i % MODEL_COLORS.length]} radius={[4, 4, 0, 0]} minPointSize={2}>
                    <LabelList dataKey={label(m)} position="top" formatter={(v) => (typeof v === 'number' ? `${v}%` : '')} className="fill-slate-500 text-xs" />
                  </Bar>
                ))}
              </BarChart>
            </ResponsiveContainer>
          </Card>
        </Section>

        <Section title="Critic variants on all 83 cases" subtitle="Includes v1 and v2, where the verifier's checks were written after seeing the cases, so the verifier row is optimistic here. Use the held-out table above for the comparison.">
          <Table head={['Method', 'Bugs caught (of 50)', 'Detection', 'Correct queries flagged (of 33)', 'False-positive rate']}>
            <Row muted cells={['Deterministic verifier', caught(verifier.all), rate(verifier.all.tp, verifier.all.tp + verifier.all.fn), falseAlarms(verifier.all), rate(verifier.all.fp, verifier.all.fp + verifier.all.tn)]} />
            {report.per_model.map((m) =>
              VARIANTS.map((variant) => {
                const c = m.critics[variant]
                if (!c) return null
                const [tp, fn, fp, tn] = c.tp_fn_fp_tn
                return <Row key={`${m.model}-${variant}`} cells={[`${label(m.model)} critic, ${VARIANT_LABELS[variant]}`, ratio(tp, tp + fn), rate(tp, tp + fn), ratio(fp, fp + tn), rate(fp, fp + tn)]} />
              }),
            )}
          </Table>
        </Section>

        <Section title="Cost and latency" subtitle="NVIDIA NIM free tier, so every call cost $0. Wall time includes waiting for the 20 requests/minute limit; the verifier itself runs in milliseconds.">
          <Table head={['Model', 'Mode', 'Cases', 'LLM calls / case', 'Tokens / case', 'Mean wall time / case']}>
            {report.per_model.map((m) =>
              Object.entries(m.cost).map(([mode, c]) => (
                <Row key={`${m.model}-${mode}`} cells={[label(m.model), MODE_LABELS[mode] ?? mode, c.cases, c.calls_per_case, c.tokens_per_case.toLocaleString(), `${c.mean_wall_time_s}s`]} />
              )),
            )}
          </Table>
        </Section>

        <p className="text-xs text-slate-400">
          Sources: {Object.values(report.sources).join(' · ')}
        </p>
      </div>
    </div>
  )
}
