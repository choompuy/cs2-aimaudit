import React from 'react'
import ReactDOM from 'react-dom/client'
import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes, useSearchParams } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { queryClient } from './app/query'
import { bootstrapApi } from './lib/api'

// Pages are split into their own chunks: Recharts and the replay renderer load on first use.
const DashboardPage = React.lazy(() => import('./pages/DashboardPage').then((m) => ({ default: m.DashboardPage })))
const MatchesPage = React.lazy(() => import('./pages/MatchesPage').then((m) => ({ default: m.MatchesPage })))
const MatchPage = React.lazy(() => import('./pages/MatchPage').then((m) => ({ default: m.MatchPage })))
const DashboardModulePage = React.lazy(() => import('./pages/DashboardModulePage').then((m) => ({ default: m.DashboardModulePage })))
const MapDetailPage = React.lazy(() => import('./pages/MapDetailPage').then((m) => ({ default: m.MapDetailPage })))
const SettingsPage = React.lazy(() => import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage })))
const MODULES = ['aim', 'duels', 'utility', 'impact', 'progress'] as const
import './styles/index.css'

// /maps is the card grid; the old /maps?maps=de_x link lands on the map's own page
function MapsIndex() {
  const [search] = useSearchParams()
  const maps = search.getAll('maps').filter(Boolean)
  if (maps.length === 1) return <Navigate to={`/maps/${encodeURIComponent(maps[0])}`} replace />
  return <DashboardModulePage module="maps" />
}

function BootCard({ children }: { children: React.ReactNode }) {
  return (
    <main className="boot-screen">
      <div className="boot-card">
        <div className="brand">
          <span className="brand-mark">A</span>
          <span>
            aim<span className="brand-muted">audit</span>
          </span>
        </div>
        {children}
      </div>
    </main>
  )
}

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
      <BootCard>
        <h1>Local API unavailable</h1>
        <p>{failure}</p>
        <p>Start the FastAPI development server on 127.0.0.1:8765, then reload this page.</p>
      </BootCard>
    )
  if (!ready)
    return (
      <BootCard>
        <p>Connecting to local analysis service…</p>
      </BootCard>
    )
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="matches" element={<MatchesPage />} />
            <Route path="match/:demoId/:tab?" element={<MatchPage />} />
            <Route path="maps" element={<MapsIndex />} />
            <Route path="maps/:map" element={<MapDetailPage />} />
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
