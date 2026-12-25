import { Button, FileButton } from '../components/Controls'
import { useCallback, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient, type UseMutationResult } from '@tanstack/react-query'
import { api, type LibraryMatch, type LibraryResponse } from '../lib/api'
import { DataTable, simplePayload } from '../components/DataTable'
import type { Translate } from '../lib/i18n'
import { PageHeader } from '../components/PageHeader'
import { JobProgress, type JobData } from '../components/JobProgress'
import { useTranslations } from '../lib/i18n'
import { prettyMap } from '../lib/cells'
import { useMapArtwork } from '../lib/mapArtwork'
import { MapCell } from '../components/MapCell'
import { RankDisplay } from '../components/PlayerIdentity'
import { ChoiceSwitch, DateRangeFields, FilterSelect, StateCheckList } from '../components/FilterFields'

type ImportStatus = { helper_installed: boolean; helper_version: string; steam_id64_configured: boolean }

const formatCount = (v: unknown) => (typeof v === 'number' ? String(Math.round(v)) : '—')

const MATCH_KINDS = ['competitive', 'premier', 'wingman', 'faceit', 'other', 'manual'] as const

type RowActionMutation = UseMutationResult<{ job_id: string }, Error, { action: 'download' | 'local'; matchId: string }>

// the library's mutations, the running job and what a finished job refreshes
function useMatchActions() {
  const client = useQueryClient()
  const [jobId, setJobId] = useState<string | null>(null)
  const refreshAll = () => {
    client.invalidateQueries({ queryKey: ['library'] })
    client.invalidateQueries({ queryKey: ['dashboard'] })
  }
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
    onSuccess: refreshAll,
  })
  const remove = useMutation({
    mutationFn: (demoId: string) => api(`/api/library/${encodeURIComponent(demoId)}`, { method: 'DELETE' }),
    onSuccess: refreshAll,
  })
  const finishJob = useCallback(
    (_job: JobData) => {
      client.invalidateQueries({ queryKey: ['library'] })
      client.invalidateQueries({ queryKey: ['dashboard'] })
      client.invalidateQueries({ queryKey: ['import-status'] })
    },
    [client],
  )
  return { jobId, refresh, rowAction, upload, remove, finishJob }
}

function MatchesHeaderActions({
  helperReady,
  refresh,
  upload,
  t,
}: {
  helperReady: boolean
  refresh: UseMutationResult<{ job_id: string }, Error, void>
  upload: UseMutationResult<unknown, Error, File>
  t: Translate
}) {
  return (
    <div className="matches-actions">
      <Button disabled={!helperReady || refresh.isPending} onClick={() => refresh.mutate()}>
        {refresh.isPending ? t('refreshing', 'Starting…') : t('refresh_steam_matches', 'Refresh Steam matches')}
      </Button>
      <FileButton
        accept=".dem,.dem.bz2,.dem.gz,.dem.zst,.bz2,.gz,.zst,.zip"
        disabled={upload.isPending}
        onChange={(event) => {
          const file = event.target.files?.[0]
          if (file) upload.mutate(file)
          event.currentTarget.value = ''
        }}
      >
        {upload.isPending ? t('importing', 'Importing…') : t('import_demo', 'Import demo')}
      </FileButton>
    </div>
  )
}

// the optional-Steam hints above the list
function ImportNotes({ helperReady, status, t }: { helperReady: boolean; status?: ImportStatus; t: Translate }) {
  return (
    <>
      {!helperReady && (
        <div className="filter-note">
          {t(
            'steam_helper_required',
            'Steam history and automatic demo downloads are optional; importing local demos does not need Steam or CS2 running.',
          )}{' '}
          <Link to="/settings">{t('install_it_settings', 'Install it in Settings')}</Link>.
        </div>
      )}
      {status && !status.steam_id64_configured && (
        <div className="filter-note">
          {t('steam_id_not_configured', 'No Steam account detected. Open a match and pick yourself to identify your player.')}
        </div>
      )}
    </>
  )
}

// the last cell of a row: remove a saved demo, or download / import a listed one
function RowAction({
  match,
  rowAction,
  remove,
  t,
}: {
  match: LibraryMatch
  rowAction: RowActionMutation
  remove: UseMutationResult<unknown, Error, string>
  t: Translate
}) {
  if (match.demo_id)
    return (
      <Button
        variant="danger"
        scale="sm"
        className="table-action danger"
        onClick={() => {
          if (window.confirm(t('remove_demo_confirm', 'Remove demo {map} from the library?').replace('{map}', match.map ?? '')))
            remove.mutate(match.demo_id!)
        }}
      >
        {t('remove', 'Remove')}
      </Button>
    )
  if (match.match_id && match.demo_state === 'ready')
    return (
      <Button
        className="table-action"
        disabled={rowAction.isPending}
        onClick={() => rowAction.mutate({ action: 'download', matchId: match.match_id! })}
      >
        {t('download', 'Download')}
      </Button>
    )
  if (match.match_id && match.demo_state === 'manual')
    return (
      <Button
        scale="sm"
        className="table-action"
        disabled={rowAction.isPending}
        onClick={() => rowAction.mutate({ action: 'local', matchId: match.match_id! })}
      >
        {t('import', 'Import')}
      </Button>
    )
  if (match.demo_state === 'expired') return <span className="table-muted">{t('demo_expired', 'Download expired')}</span>
  return null
}

export function MatchesPage() {
  const { t, language } = useTranslations()
  const library = useQuery({
    queryKey: ['library'],
    queryFn: () => api<LibraryResponse>('/api/library'),
    refetchInterval: (query) => (query.state.data?.ranks_pending ? 3000 : false),
  })
  const importStatus = useQuery({ queryKey: ['import-status'], queryFn: () => api<ImportStatus>('/api/import/status') })
  const { jobId, refresh, rowAction, upload, remove, finishJob } = useMatchActions()
  const helperReady = importStatus.data?.helper_installed ?? false
  const navigate = useNavigate()
  const byKey = useMemo(() => new Map((library.data?.matches ?? []).map((match) => [match.key, match])), [library.data])
  const { artOf } = useMapArtwork(
    (library.data?.matches ?? []).flatMap((match) => (match.map ? [match.map] : [])),
    true,
  )
  const [mapSel, setMapSel] = useState<ReadonlySet<string>>(new Set())
  const [result, setResult] = useState('')
  const [mode, setMode] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const mapOptions = useMemo(() => {
    const maps = new Set((library.data?.matches ?? []).map((match) => match.map).filter((map): map is string => Boolean(map)))
    return [...maps].sort().map((map) => ({ value: map, label: prettyMap(map) }))
  }, [library.data])
  const modeOptions = useMemo(() => {
    const kinds = new Set((library.data?.matches ?? []).map((match) => match.kind).filter((kind): kind is string => Boolean(kind)))
    return MATCH_KINDS.filter((kind) => kinds.has(kind))
  }, [library.data])
  const visibleMatches = useMemo(
    () =>
      (library.data?.matches ?? []).filter((match) => {
        if (mapSel.size && !(match.map && mapSel.has(match.map))) return false
        if (result && match.result !== result) return false
        if (mode && match.kind !== mode) return false
        const day = match.played_at?.slice(0, 10) ?? ''
        if (dateFrom && (!day || day < dateFrom)) return false
        if (dateTo && (!day || day > dateTo)) return false
        return true
      }),
    [library.data, mapSel, result, mode, dateFrom, dateTo],
  )

  return (
    <>
      <PageHeader
        title={t('nav_matches', 'Matches')}
        description={t('steam_matches_history', 'Steam match history and local demo library')}
        trailing={<MatchesHeaderActions helperReady={helperReady} refresh={refresh} upload={upload} t={t} />}
      />
      <ImportNotes helperReady={helperReady} status={importStatus.data} t={t} />
      {jobId && <JobProgress jobId={jobId} onFinished={finishJob} />}
      {refresh.error && <div className="state-panel state-error">{refresh.error.message}</div>}
      {rowAction.error && <div className="state-panel state-error">{rowAction.error.message}</div>}
      {upload.error && <div className="state-panel state-error">{upload.error.message}</div>}
      {remove.error && <div className="state-panel state-error">{remove.error.message}</div>}
      {library.isLoading && <div className="state-panel">{t('loading_library', 'Loading library…')}</div>}
      {library.error && <div className="state-panel state-error">{library.error.message}</div>}
      {library.data && (
        <>
          <LibraryFilters
            mapOptions={mapOptions}
            mapSel={mapSel}
            setMapSel={setMapSel}
            result={result}
            setResult={setResult}
            modeOptions={modeOptions}
            mode={mode}
            setMode={setMode}
            dateFrom={dateFrom}
            dateTo={dateTo}
            setDateRange={(from, to) => {
              setDateFrom(from)
              setDateTo(to)
            }}
            t={t}
          />
          <section className="matches-list">
            <div className="table-toolbar">
              <strong>{t('match_count', 'Matches: {n}').replace('{n}', String(visibleMatches.length))}</strong>
              <span>
                {t('local_cache', 'Local cache')} · {library.data.signature}
                {library.data.ranks_pending && ` · ${t('loading_match_ranks', 'Loading ranks…')}`}
              </span>
            </div>
            <DataTable
              settingsKey="matches-list"
              payload={matchesPayload(visibleMatches, t, language, library.data.benchmarks?.metrics?.rating?.bands)}
              renderCell={(column, row, text) =>
                column.k === 'map' ? (
                  <MapCell icon={artOf(byKey.get(row.k)?.map)?.icon} name={text} />
                ) : column.k === 'match_rank' ? (
                  <RankDisplay rank={byKey.get(row.k)?.rank} rankImages={library.data?.rank_images} />
                ) : undefined
              }
              onRowClick={(row) => {
                const id = byKey.get(row.k)?.demo_id
                if (id) navigate(`/match/${encodeURIComponent(id)}/overview`)
              }}
              trailing={{
                label: t('match_action', 'Action'),
                render: (row) => {
                  const match = byKey.get(row.k)
                  return match ? <RowAction match={match} rowAction={rowAction} remove={remove} t={t} /> : null
                },
              }}
            />
          </section>
        </>
      )}
    </>
  )
}

// the library's own filters: map, result, mode and a date range, applied client-side
function LibraryFilters({
  mapOptions,
  mapSel,
  setMapSel,
  result,
  setResult,
  modeOptions,
  mode,
  setMode,
  dateFrom,
  dateTo,
  setDateRange,
  t,
}: {
  mapOptions: { value: string; label: string }[]
  mapSel: ReadonlySet<string>
  setMapSel: (next: ReadonlySet<string>) => void
  result: string
  setResult: (value: string) => void
  modeOptions: readonly string[]
  mode: string
  setMode: (value: string) => void
  dateFrom: string
  dateTo: string
  setDateRange: (from: string, to: string) => void
  t: Translate
}) {
  const datesActive = Boolean(dateFrom || dateTo)
  const active = mapSel.size + (result ? 1 : 0) + (mode ? 1 : 0) + (datesActive ? 1 : 0)
  return (
    <div className="filter-bar matches-filter-bar">
      {mapOptions.length > 0 && (
        <FilterSelect label={t('flt_map', 'Map')} count={mapSel.size}>
          <StateCheckList options={mapOptions} selected={mapSel} onChange={setMapSel} />
        </FilterSelect>
      )}
      <ChoiceSwitch
        label={t('mflt_result', 'Result')}
        value={result}
        onChange={setResult}
        options={[
          { value: '', label: t('all', 'All') },
          { value: 'win', label: t('result_win', 'Win') },
          { value: 'loss', label: t('result_loss', 'Loss') },
          { value: 'tie', label: t('result_tie', 'Tie') },
        ]}
      />
      {modeOptions.length > 1 && (
        <ChoiceSwitch
          label={t('match_mode', 'Mode')}
          value={mode}
          onChange={setMode}
          options={[{ value: '', label: t('all', 'All') }, ...modeOptions.map((kind) => ({ value: kind, label: t(`kind_${kind}`, kind) }))]}
        />
      )}
      <details className="filter-popover">
        <summary className={datesActive ? 'selected' : undefined}>
          <span className="filter-summary-text">
            {t('mflt_range', 'Dates')}
            {datesActive && ` · ${dateFrom || '…'} – ${dateTo || '…'}`}
          </span>
        </summary>
        <div className="filter-panel period-custom-panel">
          <DateRangeFields from={dateFrom} to={dateTo} onChange={setDateRange} t={t} />
        </div>
      </details>
      <Button
        className="filter-reset"
        disabled={!active}
        onClick={() => {
          setMapSel(new Set())
          setResult('')
          setMode('')
          setDateRange('', '')
        }}
      >
        {t('flt_reset', 'Reset filters')}
      </Button>
    </div>
  )
}

const RESULT_TONE: Record<string, string> = { win: 'positive', loss: 'negative', tie: 'normal' }

function matchesPayload(matches: LibraryMatch[], t: Translate, language: string, ratingBands?: [number, number, number]) {
  const dateFmt = new Intl.DateTimeFormat(language, { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
  const rows = matches.map((match) => ({
    ...match,
    map: match.map ? prettyMap(match.map) : t('unknown_map', 'Unknown map'),
    // newest first on the first click: the sort value is the negative timestamp
    date: match.played_at ? -Date.parse(match.played_at) : null,
    score_text: match.score ? `${match.score[0]} : ${match.score[1]}` : '—',
    match_rank: match.rank?.new ?? null,
    kills: match.line?.kills ?? null,
    deaths: match.line?.deaths ?? null,
    assists: match.line?.assists ?? null,
    kd: match.line?.kd ?? null,
    adr: match.line?.adr ?? null,
    hs: match.line?.hs_pct ?? null,
    kast: match.line?.kast ?? null,
    rating: match.line?.rating ?? null,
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
      { key: 'match_rank', label: t('col_match_rank', 'Rank') },
      ...(
        [
          ['kills', t('col_kills', 'Kills')],
          ['deaths', t('col_deaths', 'Deaths')],
          ['assists', t('col_assists', 'Assists')],
        ] as const
      ).map(([key, label]) => ({ key, label, kind: 'num' as const, basic: false, format: formatCount })),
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
    ],
    {
      empty: t('empty_library', 'No matches in the local library yet.'),
      rowKey: (row) => row.key,
      stripe: (row) => RESULT_TONE[row.result ?? ''] ?? null,
    },
  )
}
