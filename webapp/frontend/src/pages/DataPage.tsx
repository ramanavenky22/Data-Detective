import { Ban, Clock, Database, FileJson, Lock, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api'
import { Card, Spinner } from '../components/ui'
import type { DatabaseInfo } from '../types'

const GUARDRAILS = [
  { icon: Lock, title: 'Read-only tools', text: 'The agent can only run a single SELECT statement per call; anything else is rejected before it reaches the database.' },
  { icon: Ban, title: 'No external access', text: 'File and network access is disabled inside DuckDB, so queries cannot read files or URLs.' },
  { icon: Clock, title: 'Resource limits', text: 'Each query is cancelled after 10 seconds and at most 50 rows are returned to the model.' },
  { icon: ShieldCheck, title: 'Question screening', text: 'Requests to modify data or override instructions are refused by rule; questions the data cannot answer are refused by a scope check.' },
  { icon: FileJson, title: 'Structured logging', text: 'Every prompt, model response, tool call, token count and verifier check is saved per question and viewable as a raw log.' },
]

export default function DataPage() {
  const [info, setInfo] = useState<DatabaseInfo | null>(null)
  useEffect(() => {
    api.database().then(setInfo).catch(() => {})
  }, [])

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl space-y-8 px-6 py-8">
        <header>
          <h1 className="text-2xl font-semibold tracking-tight">Data & guardrails</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">
            A small synthetic order-management database. It is deliberately tiny so every benchmark answer can be checked by hand,
            and it contains the traps that cause plausible-but-wrong SQL: repeat customers, an order with two discounts and a
            cancelled order.
          </p>
        </header>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold tracking-tight">Tables</h2>
          {!info ? (
            <Spinner label="Loading schema…" />
          ) : (
            <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
              {info.tables.map((table) => (
                <Card key={table.name} className="p-4">
                  <div className="mb-2 flex items-center gap-2">
                    <Database className="size-4 text-indigo-500" />
                    <span className="font-mono text-sm font-semibold">{table.name}</span>
                    <span className="ml-auto text-xs text-slate-400">{table.rows} rows</span>
                  </div>
                  <ul className="space-y-0.5">
                    {table.columns.map((c) => (
                      <li key={c.name} className="flex justify-between font-mono text-xs">
                        <span className="text-slate-700">{c.name}</span>
                        <span className="text-slate-400">{c.type.toLowerCase()}</span>
                      </li>
                    ))}
                  </ul>
                </Card>
              ))}
            </div>
          )}
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold tracking-tight">Guardrails</h2>
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
            {GUARDRAILS.map(({ icon: Icon, title, text }) => (
              <Card key={title} className="p-4">
                <div className="mb-1 flex items-center gap-2 text-sm font-semibold">
                  <Icon className="size-4 text-emerald-600" /> {title}
                </div>
                <p className="text-sm text-slate-600">{text}</p>
              </Card>
            ))}
          </div>
        </section>
      </div>
    </div>
  )
}
