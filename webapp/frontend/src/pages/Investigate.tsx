import { ArrowUp, MessageSquarePlus, ShieldCheck, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, ask } from '../api'
import { TurnCard } from '../components/TurnCard'
import { cx } from '../components/ui'
import { applyEvent, newTurn, savedToView } from '../turnState'
import type { ModelInfo, SessionSummary, TurnView } from '../types'

const EXTRA_EXAMPLES = ['Which product category brings in the most completed revenue?', 'Delete all cancelled orders']

function usePersistentState<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => {
    const stored = localStorage.getItem(key)
    return stored ? (JSON.parse(stored) as T) : initial
  })
  useEffect(() => localStorage.setItem(key, JSON.stringify(value)), [key, value])
  return [value, setValue] as const
}

export default function Investigate() {
  const { sessionId } = useParams()
  const navigate = useNavigate()
  const [sessions, setSessions] = useState<SessionSummary[]>([])
  const [turns, setTurns] = useState<TurnView[]>([])
  const [live, setLive] = useState<TurnView | null>(null)
  const [models, setModels] = useState<ModelInfo[]>([])
  const [examples, setExamples] = useState<string[]>([])
  const [question, setQuestion] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [model, setModel] = usePersistentState('dd.model', 'gemini-flash')
  const [maxRepairs, setMaxRepairs] = usePersistentState('dd.maxRepairs', 1)
  const [verifierInLoop, setVerifierInLoop] = usePersistentState('dd.verifierInLoop', false)
  const bottomRef = useRef<HTMLDivElement>(null)

  const refreshSessions = useCallback(() => api.sessions().then(setSessions).catch(() => {}), [])

  useEffect(() => {
    refreshSessions()
    api.models().then(setModels).catch((e) => setError(e.message))
    api.database().then((d) => setExamples([...d.example_questions.slice(0, 5), ...EXTRA_EXAMPLES])).catch(() => {})
  }, [refreshSessions])

  useEffect(() => {
    if (!sessionId) {
      setTurns([])
      return
    }
    api
      .session(sessionId)
      .then((s) => setTurns(s.turns.map(savedToView)))
      .catch(() => navigate('/', { replace: true }))
  }, [sessionId, navigate])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [turns.length, live?.rounds.length, live?.status, live?.plan])

  async function submit(text: string) {
    const q = text.trim()
    if (!q || live) return
    setError(null)
    setQuestion('')
    let id = sessionId
    if (!id) {
      id = (await api.createSession()).id
      navigate(`/session/${id}`)
    }
    let current = newTurn(q, model)
    setLive(current)
    try {
      await ask(id, { question: q, model, max_repairs: maxRepairs, verifier_in_loop: verifierInLoop }, (event) => {
        current = applyEvent(current, event)
        setLive(current)
      })
      setTurns((prev) => [...prev, current])
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setLive(null)
      refreshSessions()
    }
  }

  async function removeSession(id: string) {
    await api.deleteSession(id)
    if (id === sessionId) navigate('/')
    refreshSessions()
  }

  const selectedModel = models.find((m) => m.name === model)
  const visibleSessions = sessions.filter((s) => s.turns > 0 || s.id === sessionId)

  return (
    <div className="flex h-full min-h-0">
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-200 bg-white md:flex">
        <div className="p-3">
          <button
            type="button"
            onClick={() => navigate('/')}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <MessageSquarePlus className="size-4" /> New investigation
          </button>
        </div>
        <div className="px-3 pb-1 text-[11px] font-semibold tracking-wide text-slate-400 uppercase">Sessions</div>
        <nav className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-2 pb-3">
          {visibleSessions.length === 0 && <p className="px-2 py-1 text-xs text-slate-400">No sessions yet.</p>}
          {visibleSessions.map((s) => (
            <div
              key={s.id}
              className={cx(
                'group flex items-center gap-1 rounded-lg px-2 py-1.5 text-sm',
                s.id === sessionId ? 'bg-indigo-50 text-indigo-900' : 'text-slate-700 hover:bg-slate-50',
              )}
            >
              <button type="button" onClick={() => navigate(`/session/${s.id}`)} className="min-w-0 flex-1 text-left">
                <div className="truncate">{s.title}</div>
                <div className="text-[11px] text-slate-400">
                  {s.turns} question{s.turns === 1 ? '' : 's'} · {new Date(s.created_at).toLocaleDateString()}
                </div>
              </button>
              <button
                type="button"
                onClick={() => removeSession(s.id)}
                className="rounded p-1 text-slate-300 opacity-0 group-hover:opacity-100 hover:bg-rose-50 hover:text-rose-500"
                title="Delete session"
              >
                <Trash2 className="size-3.5" />
              </button>
            </div>
          ))}
        </nav>
      </aside>

      <section className="flex min-w-0 flex-1 flex-col">
        <div className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto max-w-4xl space-y-8 px-4 py-6">
            {turns.length === 0 && !live && (
              <div className="py-10 text-center">
                <div className="mx-auto mb-4 flex size-12 items-center justify-center rounded-2xl bg-indigo-600 text-white shadow">
                  <ShieldCheck className="size-6" />
                </div>
                <h1 className="text-2xl font-semibold tracking-tight">Ask a question about the order data</h1>
                <p className="mx-auto mt-2 max-w-xl text-sm text-slate-500">
                  A planner designs the analysis, an executor queries the database with read-only tools, and every answer is
                  checked by both an LLM critic and a deterministic verifier. Problems are sent back for a fix.
                </p>
                <div className="mx-auto mt-6 flex max-w-2xl flex-wrap justify-center gap-2">
                  {examples.map((example) => (
                    <button
                      key={example}
                      type="button"
                      onClick={() => submit(example)}
                      className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-left text-xs text-slate-600 shadow-sm hover:border-indigo-300 hover:text-indigo-700"
                    >
                      {example}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {turns.map((turn, i) => (
              <TurnCard key={turn.id ?? i} turn={turn} sessionId={sessionId} />
            ))}
            {live && <TurnCard turn={live} sessionId={sessionId} />}
            <div ref={bottomRef} />
          </div>
        </div>

        <div className="border-t border-slate-200 bg-white/80 backdrop-blur">
          <div className="mx-auto max-w-4xl px-4 py-3">
            {error && <div className="mb-2 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
            <form
              onSubmit={(e) => {
                e.preventDefault()
                submit(question)
              }}
              className="rounded-xl border border-slate-300 bg-white shadow-sm focus-within:border-indigo-400 focus-within:ring-2 focus-within:ring-indigo-100"
            >
              <textarea
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    submit(question)
                  }
                }}
                rows={2}
                placeholder={turns.length ? 'Ask a follow-up, e.g. "now break that down by region"…' : 'e.g. What is the total revenue from completed orders for each customer segment?'}
                className="block w-full resize-none rounded-t-xl px-3.5 pt-3 text-sm outline-none placeholder:text-slate-400"
                disabled={!!live}
              />
              <div className="flex flex-wrap items-center gap-3 px-3 pt-1 pb-2.5 text-xs text-slate-600">
                <label className="flex items-center gap-1.5">
                  Model
                  <select
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                    className="rounded-md border border-slate-200 bg-white px-1.5 py-1 text-xs"
                  >
                    {models.map((m) => (
                      <option key={m.name} value={m.name} disabled={!m.available}>
                        {m.name}
                        {m.open_source ? ' (open)' : ''}
                        {m.local ? ' · local' : ''}
                        {!m.available ? ' · no key' : ''}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex items-center gap-1.5" title="How many times the critic may send the analysis back to the executor for a fix">
                  Repair rounds
                  <select
                    value={maxRepairs}
                    onChange={(e) => setMaxRepairs(Number(e.target.value))}
                    className="rounded-md border border-slate-200 bg-white px-1.5 py-1 text-xs"
                  >
                    {[0, 1, 2].map((n) => (
                      <option key={n} value={n}>{n}</option>
                    ))}
                  </select>
                </label>
                <label className="flex items-center gap-1.5" title="Also send failed deterministic checks back to the executor as fix requests">
                  <input type="checkbox" checked={verifierInLoop} onChange={(e) => setVerifierInLoop(e.target.checked)} className="accent-indigo-600" />
                  Verifier requests fixes
                </label>
                {selectedModel?.local && <span className="text-slate-400">Local models can take a few minutes.</span>}
                <button
                  type="submit"
                  disabled={!question.trim() || !!live}
                  className="ml-auto flex size-8 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm transition hover:bg-indigo-500 disabled:bg-slate-200 disabled:text-slate-400"
                  title="Ask"
                >
                  <ArrowUp className="size-4" />
                </button>
              </div>
            </form>
            <p className="mt-1.5 text-center text-[11px] text-slate-400">
              Read-only access · single SELECT queries only · requests to modify data or off-topic questions are refused
            </p>
          </div>
        </div>
      </section>
    </div>
  )
}
