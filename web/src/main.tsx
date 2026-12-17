import React from 'react'
import ReactDOM from 'react-dom/client'
import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { queryClient } from './app/query'
import { bootstrapApi } from './lib/api'

// Pages are split into their own chunks: Recharts and the replay renderer load on first use.
const DashboardPage = React.lazy(() => import('./pages/DashboardPage').then((m) => ({ default: m.DashboardPage })))
const MatchesPage = React.lazy(() => import('./pages/MatchesPage').then((m) => ({ default: m.MatchesPage })))
const MatchPage = React.lazy(() => import('./pages/MatchPage').then((m) => ({ default: m.MatchPage })))
const DashboardModulePage = React.lazy(() => import('./pages/DashboardModulePage').then((m) => ({ default: m.DashboardModulePage })))
const SettingsPage = React.lazy(() => import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage })))
const MODULES = ['aim', 'duels', 'utility', 'impact', 'maps', 'progress'] as const
import './styles/index.css'

function Bootstrap() {
  const [ready, setReady] = React.useState(false)
  const [failure, setFailure] = React.useState<string | null>(null)
  React.useEffect(() => {
    let alive = true
    bootstrapApi()
      .then(() => {
        if (alive) setReady(true)
      })
      .catch((error: unknown) => {
        if (alive) setFailure(error instanceof Error ? error.message : 'Local API is unavailable')
      })
    return () => {
      alive = false
    }
  }, [])
  if (failure)
    return (
      <main className="boot-screen">
        <div className="boot-card">
          <div className="brand">
            <span className="brand-mark">A</span>
            <span>
              aim<span className="brand-muted">audit</span>
            </span>
          </div>
          <h1>Local API unavailable</h1>
          <p>{failure}</p>
          <p>Start the FastAPI development server on 127.0.0.1:8765, then reload this page.</p>
        </div>
      </main>
    )
  if (!ready)
    return (
      <main className="boot-screen">
        <div className="boot-card">
          <div className="brand">
            <span className="brand-mark">A</span>
            <span>
              aim<span className="brand-muted">audit</span>
            </span>
          </div>
          <p>Connecting to local analysis service…</p>
        </div>
      </main>
    )
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="matches" element={<MatchesPage />} />
            <Route path="match/:demoId/:tab?" element={<MatchPage />} />
            <Route path="settings" element={<SettingsPage />} />
            {MODULES.map((module) => (
              <Route key={module} path={module} element={<DashboardModulePage module={module} />} />
            ))}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <Bootstrap />
  </React.StrictMode>,
)
