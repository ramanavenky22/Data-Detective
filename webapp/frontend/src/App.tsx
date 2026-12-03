import { BarChart3, Database, Search } from 'lucide-react'
import { NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { cx } from './components/ui'
import DataPage from './pages/DataPage'
import Evaluation from './pages/Evaluation'
import Investigate from './pages/Investigate'

const NAV = [
  { to: '/', label: 'Investigate', icon: Search, end: true },
  { to: '/evaluation', label: 'Evaluation', icon: BarChart3, end: true },
  { to: '/data', label: 'Data & guardrails', icon: Database, end: true },
]

export default function App() {
  const location = useLocation()
  return (
    <div className="flex h-full flex-col">
      <header className="flex h-14 shrink-0 items-center gap-6 border-b border-slate-200 bg-white px-4">
        <div className="flex items-center gap-2">
          <img src="/favicon.svg" alt="" className="size-7" />
          <div className="leading-tight">
            <div className="text-sm font-semibold">Data Detective</div>
            <div className="text-[11px] text-slate-500">Verified SQL analysis</div>
          </div>
        </div>
        <nav className="flex gap-1">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) => {
                const active = isActive || (to === '/' && location.pathname.startsWith('/session'))
                return cx(
                  'flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium',
                  active ? 'bg-indigo-50 text-indigo-700' : 'text-slate-600 hover:bg-slate-100',
                )
              }}
            >
              <Icon className="size-4" />
              {label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="min-h-0 flex-1">
        <Routes>
          <Route path="/" element={<Investigate />} />
          <Route path="/session/:sessionId" element={<Investigate />} />
          <Route path="/evaluation" element={<Evaluation />} />
          <Route path="/data" element={<DataPage />} />
        </Routes>
      </main>
    </div>
  )
}
