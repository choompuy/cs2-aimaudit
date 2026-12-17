import { useCallback, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type LibraryMatch, type LibraryResponse } from '../lib/api'
import { DataTable, simplePayload } from '../components/DataTable'
import type { Translate } from '../lib/i18n'
import { PageHeader } from '../components/PageHeader'
import { JobProgress, type JobData } from '../components/JobProgress'
import { useTranslations } from '../lib/i18n'

type ImportStatus = { helper_installed: boolean; helper_version: string; steam_id64_configured: boolean }

export function MatchesPage() {
  const client = useQueryClient()
  const { t, language } = useTranslations()
  const [jobId, setJobId] = useState<string | null>(null)
  const library = useQuery({ queryKey: ['library'], queryFn: () => api<LibraryResponse>('/api/library') })
  const importStatus = useQuery({ queryKey: ['import-status'], queryFn: () => api<ImportStatus>('/api/import/status') })
  const refresh = useMutation({
    mutationFn: () => api<{ job_id: string }>('/api/import/refresh', { method: 'POST' }),
    onSuccess: (result) => setJobId(result.job_id),
  })
  const rowAction = useMutation({
    mutationFn: ({ action, matchId }: { action: 'download' | 'local'; matchId: string }) =>
      api<{ job_id: string }>(`/api/import/${action}/${encodeURIComponent(matchId)}`, { method: 'POST' }),
    onSuccess: (result) => setJobId(result.job_id),
  })
  const upload = useMutation({
    mutationFn: (file: File) =>
      api('/api/settings/library/upload?filename=' + encodeURIComponent(file.name), {
        method: 'POST',
        headers: { 'Content-Type': 'application/octet-stream' },
        body: file,
      }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ['library'] })
      client.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
  const remove = useMutation({
    mutationFn: (demoId: string) => api(`/api/library/${encodeURIComponent(demoId)}`, { method: 'DELETE' }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ['library'] })
      client.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
  const finishJob = useCallback(
    (_job: JobData) => {
      client.invalidateQueries({ queryKey: ['library'] })
      client.invalidateQueries({ queryKey: ['dashboard'] })
      client.invalidateQueries({ queryKey: ['import-status'] })
    },
    [client],
  )
  const helperReady = importStatus.data?.helper_installed ?? false
  const navigate = useNavigate()
  const byKey = useMemo(() => new Map((library.data?.matches ?? []).map((match) => [match.key, match])), [library.data])

  return (
    <>
      <PageHeader
        title={t('nav_matches', 'Matches')}
        description={t('steam_matches_history', 'Steam match history and local demo library')}
        trailing={
          <div className="matches-actions">
            <button disabled={!helperReady || refresh.isPending} onClick={() => refresh.mutate()}>
              {refresh.isPending ? t('refreshing', 'Starting…') : t('refresh_steam_matches', 'Refresh Steam matches')}
            </button>
            <label className="upload-control">
              {upload.isPending ? t('importing', 'Importing…') : t('import_demo', 'Import demo')}
              <input
                type="file"
                accept=".dem,.dem.bz2,.dem.gz,.dem.zst,.bz2,.gz,.zst,.zip"
                disabled={upload.isPending}
                onChange={(event) => {
                  const file = event.target.files?.[0]
                  if (file) upload.mutate(file)
                  event.currentTarget.value = ''
                }}
              />
            </label>
          </div>
        }
      />
      {!helperReady && (
        <div className="filter-note">
          {t('steam_helper_required', 'Steam history and automatic demo downloads are optional; importing local demos does not need Steam or CS2 running.')}{' '}
          <Link to="/settings">{t('install_it_settings', 'Install it in Settings')}</Link>.
        </div>
      )}
      {importStatus.data && !importStatus.data.steam_id64_configured && (
        <div className="filter-note">
          {t('steam_id_not_configured', 'SteamID64 is not configured. Set it in Settings to identify your player.')}{' '}
          <Link to="/settings">{t('settings', 'Settings')}</Link>.
        </div>
      )}
      {jobId && <JobProgress jobId={jobId} onFinished={finishJob} />}
      {refresh.error && <div className="state-panel state-error">{refresh.error.message}</div>}
      {rowAction.error && <div className="state-panel state-error">{rowAction.error.message}</div>}
      {upload.error && <div className="state-panel state-error">{upload.error.message}</div>}
      {remove.error && <div className="state-panel state-error">{remove.error.message}</div>}
      {library.isLoading && <div className="state-panel">{t('loading_library', 'Loading library…')}</div>}
      {library.error && <div className="state-panel state-error">{library.error.message}</div>}
      {library.data && (
        <section className="matches-list">
          <div className="table-toolbar">
            <strong>{t('match_count', 'Matches: {n}').replace('{n}', String(library.data.count))}</strong>
            <span>
              {t('local_cache', 'Local cache')} · {library.data.signature}
            </span>
          </div>
          <DataTable
            settingsKey="matches-list"
            payload={matchesPayload(library.data.matches, t, language, library.data.benchmarks?.metrics?.rating?.bands)}
            onRowClick={(row) => {
              const id = byKey.get(row.k)?.demo_id
              if (id) navigate(`/match/${encodeURIComponent(id)}/overview`)
            }}
            trailing={{
              label: t('match_action', 'Action'),
              render: (row) => {
                const match = byKey.get(row.k)
                if (!match) return null
                if (match.demo_id)
                  return (
                    <button
                      className="table-action danger"
                      onClick={() => {
                        if (window.confirm(t('remove_demo_confirm', 'Remove demo {map} from the library?').replace('{map}', match.map ?? '')))
                          remove.mutate(match.demo_id!)
                      }}
                    >
                      {t('remove', 'Remove')}
                    </button>
                  )
                if (match.match_id && match.demo_state === 'ready')
                  return (
                    <button
                      className="table-action"
                      disabled={rowAction.isPending}
                      onClick={() => rowAction.mutate({ action: 'download', matchId: match.match_id! })}
                    >
                      {t('download', 'Download')}
                    </button>
                  )
                if (match.match_id && match.demo_state === 'manual')
                  return (
                    <button
                      className="table-action"
                      disabled={rowAction.isPending}
                      onClick={() => rowAction.mutate({ action: 'local', matchId: match.match_id! })}
                    >
                      {t('import', 'Import')}
                    </button>
                  )
                if (match.demo_state === 'expired') return <span className="table-muted">{t('demo_expired', 'Download expired')}</span>
                return null
              },
            }}
          />
        </section>
      )}
    </>
  )
}

const RESULT_TONE: Record<string, string> = { win: 'positive', loss: 'negative', tie: 'info' }

function matchesPayload(matches: LibraryMatch[], t: Translate, language: string, ratingBands?: [number, number, number]) {
  const dateFmt = new Intl.DateTimeFormat(language, { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
  const rows = matches.map((match) => ({
    ...match,
    map: match.map ?? t('unknown_map', 'Unknown map'),
    // newest first on the first click: the sort value is the negative timestamp
    date: match.played_at ? -Date.parse(match.played_at) : null,
    score_text: match.score ? `${match.score[0]} : ${match.score[1]}` : '—',
    kda: match.line ? `${match.line.kills ?? 0} / ${match.line.deaths ?? 0} / ${match.line.assists ?? 0}` : '—',
    kd: match.line?.kd ?? null,
    adr: match.line?.adr ?? null,
    hs: match.line?.hs_pct ?? null,
    kast: match.line?.kast ?? null,
    rating: match.line?.rating ?? null,
    status: match.has_stats ? t('analysis_ready', 'Ready') : demoStateLabel(match.demo_state, t),
  }))
  const tier = (good: number, bad: number) => (v: unknown) => (typeof v !== 'number' ? null : v >= good ? 'positive' : v < bad ? 'negative' : null)
  return simplePayload(
    rows,
    [
      { key: 'map', label: t('col_mmap', 'Map'), kind: 'text', sticky: true },
      {
        key: 'date',
        label: t('match_date', 'Date'),
        format: (_v, row) => (row.played_at ? dateFmt.format(new Date(row.played_at)) : '—'),
        best: 'low',
      },
      { key: 'score_text', label: t('match_score', 'Score'), kind: 'badge', tone: (_v, row) => RESULT_TONE[row.result ?? ''] ?? null },
      { key: 'kda', label: 'K / D / A', kind: 'text' },
      {
        key: 'rating',
        label: t('col_rating', 'Rating'),
        kind: 'rating',
        format: (v) => (typeof v === 'number' ? v.toFixed(2) : '—'),
        grade: { excellent: ratingBands?.[0] ?? 1.4, good: ratingBands?.[1] ?? 1.1, bad: ratingBands?.[2] ?? 0.9 },
      },
      { key: 'kd', label: 'K/D', kind: 'badge', format: (v) => (typeof v === 'number' ? v.toFixed(2) : '—'), tone: tier(1.1, 0.9) },
      { key: 'adr', label: 'ADR', format: (v) => (typeof v === 'number' ? String(Math.round(v)) : '—'), tone: tier(85, 65) },
      { key: 'kast', label: 'KAST', format: (v) => (typeof v === 'number' ? `${Math.round(v)}%` : '—') },
      { key: 'hs', label: 'HS%', format: (v) => (typeof v === 'number' ? `${Math.round(v)}%` : '—') },
      { key: 'status', label: t('match_analysis', 'Analysis'), kind: 'text' },
    ],
    {
      empty: t('empty_library', 'No matches in the local library yet.'),
      rowKey: (row) => row.key,
      stripe: (row) => RESULT_TONE[row.result ?? ''] ?? null,
    },
  )
}

function demoStateLabel(state: string, t: (key: string, fallback: string) => string): string {
  if (state === 'downloaded') return t('demo_downloaded', 'Not analyzed yet')
  if (state === 'ready') return t('demo_ready', 'Demo available')
  if (state === 'manual') return t('demo_manual', 'Local demo found')
  if (state === 'expired') return t('demo_expired', 'Download expired')
  return t('demo_missing', 'Demo unavailable')
}
