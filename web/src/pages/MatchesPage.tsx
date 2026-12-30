import { Button, FileButton } from '../components/Controls'
import { useCallback, useMemo, useState, type DragEvent, type ReactNode } from 'react'
import { usePersistentState } from '../hooks/usePersistentState'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient, type UseMutationResult } from '@tanstack/react-query'
import { api, type LibraryMatch, type LibraryResponse } from '../lib/api'
import { DataTable, simplePayload } from '../components/DataTable'
import type { Translate } from '../lib/i18n'
import { PageHeader } from '../components/PageHeader'
import { useTranslations } from '../lib/i18n'
import { prettyMap } from '../lib/cells'
import { useMapArtwork } from '../lib/mapArtwork'
import { MapCell } from '../components/MapCell'
import { RankDisplay } from '../components/PlayerIdentity'
import { FaceitBadge } from '../components/FaceitBadge'
import { ChoiceList, DateRangeFields, FilterSelect, StateCheckList } from '../components/FilterFields'
import { isJobActive, useJobs } from '../lib/jobs'
import { useAccounts } from '../lib/accounts'

type ImportStatus = {
  helper_installed: boolean
  helper_version: string
  steam_id64_configured: boolean
  faceit?: { configured: boolean }
}

const formatCount = (v: unknown) => (typeof v === 'number' ? String(Math.round(v)) : '—')

/** persisted filter values: arrays now, a legacy single string still parses */
function asList(raw: unknown): string[] {
  if (Array.isArray(raw)) return raw.filter((v): v is string => typeof v === 'string')
  return typeof raw === 'string' && raw ? [raw] : []
}

const MATCHES_CAP = 120
const MATCH_KINDS = ['competitive', 'premier', 'wingman', 'faceit', 'other'] as const
// same set the file picker accepts
const DEMO_FILE_RE = /\.(?:dem(?:\.(?:bz2|gz|zst))?|bz2|gz|zst|zip)$/i

type RowActionMutation = UseMutationResult<{ job_id: string }, Error, { action: 'download' | 'local'; matchId: string; provider?: string | null }>

// the library's mutations; submitted jobs show up in the global JobTray
function useMatchActions() {
  const client = useQueryClient()
  const trackJob = () => client.invalidateQueries({ queryKey: ['jobs'] })
  const refreshAll = () => {
    client.invalidateQueries({ queryKey: ['library'] })
    client.invalidateQueries({ queryKey: ['dashboard'] })
  }
  const refresh = useMutation({
    mutationFn: () => api<{ job_id: string }>('/api/import/refresh', { method: 'POST' }),
    onSuccess: trackJob,
  })
  const faceitRefresh = useMutation({
    mutationFn: () => api<{ job_id: string }>('/api/import/faceit/refresh', { method: 'POST' }),
    onSuccess: trackJob,
  })
  const rowAction = useMutation({
    mutationFn: ({ action, matchId, provider }: { action: 'download' | 'local'; matchId: string; provider?: string | null }) =>
      api<{ job_id: string }>(`/api/import/${provider === 'faceit' ? 'faceit/download' : `${action}`}/${encodeURIComponent(matchId)}`, {
        method: 'POST',
      }),
    onSuccess: trackJob,
  })
  const upload = useMutation({
    // one POST per file, sequentially: each demo can be hundreds of MB and
    // parallel streams would saturate the same local server anyway
    mutationFn: async (files: File[]) => {
      const failures: string[] = []
      let imported = 0
      for (const file of files) {
        try {
          await api('/api/settings/library/upload?filename=' + encodeURIComponent(file.name), {
            method: 'POST',
            headers: { 'Content-Type': 'application/octet-stream' },
            body: file,
          })
          imported += 1
        } catch (error) {
          failures.push(`${file.name}: ${error instanceof Error ? error.message : String(error)}`)
        }
      }
      if (failures.length) {
        throw new Error(
          `${imported}/${files.length} imported. Failed: ${failures.slice(0, 5).join('; ')}${failures.length > 5 ? ` …+${failures.length - 5}` : ''}`,
        )
      }
      return { imported }
    },
    onSettled: refreshAll,
  })
  const remove = useMutation({
    mutationFn: (demoId: string) => api(`/api/library/${encodeURIComponent(demoId)}`, { method: 'DELETE' }),
    onSuccess: refreshAll,
  })
  return { refresh, faceitRefresh, rowAction, upload, remove }
}

function MatchesHeaderActions({
  helperReady,
  faceitReady,
  faceitTitle,
  refresh,
  faceitRefresh,
  upload,
  t,
}: {
  helperReady: boolean
  faceitReady: boolean
  faceitTitle?: string
  refresh: UseMutationResult<{ job_id: string }, Error, void>
  faceitRefresh: UseMutationResult<{ job_id: string }, Error, void>
  upload: UseMutationResult<unknown, Error, File[]>
  t: Translate
}) {
  // a refresh job keeps running after the POST returns; keep the button busy
  // until the job itself reaches a final state
  const jobs = useJobs().data?.jobs ?? []
  const steamBusy = jobs.some((job) => job.kind === 'refresh_matches' && isJobActive(job))
  const faceitBusy = jobs.some((job) => job.kind === 'refresh_faceit' && isJobActive(job))
  const steamLabel = refresh.isPending
    ? t('refreshing', 'Starting…')
    : steamBusy
      ? t('job_running', 'Running')
      : t('refresh_steam_matches', 'Refresh Steam matches')
  const faceitLabel = faceitRefresh.isPending
    ? t('refreshing', 'Starting…')
    : faceitBusy
      ? t('job_running', 'Running')
      : faceitReady
        ? t('refresh_faceit_matches', 'Refresh FACEIT matches')
        : t('faceit_not_connected_btn', 'FACEIT is not connected')
  return (
    <div className="matches-actions">
      <Button
        className="action-stable"
        disabled={!faceitReady || faceitRefresh.isPending || faceitBusy}
        title={faceitTitle}
        onClick={() => faceitRefresh.mutate()}
      >
        {faceitLabel}
      </Button>
      <Button className="action-stable" disabled={!helperReady || refresh.isPending || steamBusy} onClick={() => refresh.mutate()}>
        {steamLabel}
      </Button>
      <FileButton
        className="action-stable"
        accept=".dem,.dem.bz2,.dem.gz,.dem.zst,.bz2,.gz,.zst,.zip"
        multiple
        disabled={upload.isPending}
        onChange={(event) => {
          const files = Array.from(event.target.files ?? [])
          if (files.length) upload.mutate(files)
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
  lang,
  t,
}: {
  match: LibraryMatch
  rowAction: RowActionMutation
  remove: UseMutationResult<unknown, Error, string>
  lang: string
  t: Translate
}) {
  // The site link is a download helper: once the demo is in the library the
  // row only needs Remove, so the link shows solely for not-yet-downloaded rows.
  const href = match.page_url?.replace('{lang}', lang)
  const faceitLink =
    match.provider === 'faceit' && href && !match.demo_id ? (
      <a
        className="ui-button ui-button--secondary ui-button--sm table-action"
        href={href}
        target="_blank"
        rel="noreferrer"
        title={t('open_on_faceit_hint', 'Open the match on FACEIT to download its demo')}
      >
        {t('open_on_faceit', 'FACEIT ↗')}
      </a>
    ) : null
  let action: ReactNode = null
  if (match.demo_id)
    action = (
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
  else if (match.match_id && match.demo_state === 'ready')
    action = (
      <Button
        className="table-action"
        disabled={rowAction.isPending}
        onClick={() => rowAction.mutate({ action: 'download', matchId: match.match_id!, provider: match.provider })}
      >
        {t('download', 'Download')}
      </Button>
    )
  else if (match.match_id && match.demo_state === 'manual')
    action = (
      <Button
        scale="sm"
        className="table-action"
        disabled={rowAction.isPending}
        onClick={() => rowAction.mutate({ action: 'local', matchId: match.match_id! })}
      >
        {t('import', 'Import')}
      </Button>
    )
  else if (match.demo_state === 'expired') action = <span className="table-muted">{t('demo_expired', 'Download expired')}</span>
  return (
    <>
      {action}
      {faceitLink}
    </>
  )
}

export function MatchesPage() {
  const { t, language } = useTranslations()
  const accounts = useAccounts()
  const account = accounts.data?.active ?? ''
  const library = useQuery({
    queryKey: ['library', account],
    queryFn: () => api<LibraryResponse>(`/api/library?account=${encodeURIComponent(account)}`),
    refetchInterval: (query) => (query.state.data?.ranks_pending ? 3000 : false),
  })
  const importStatus = useQuery({ queryKey: ['import-status'], queryFn: () => api<ImportStatus>('/api/import/status') })
  const { refresh, faceitRefresh, rowAction, upload, remove } = useMatchActions()
  const helperReady = importStatus.data?.helper_installed ?? false
  const faceitReady = importStatus.data?.faceit?.configured ?? false
  const faceitTitle =
    importStatus.data && !faceitReady ? t('faceit_not_configured', 'FACEIT is not connected — add an API key in Settings.') : undefined
  const navigate = useNavigate()
  const byKey = useMemo(() => new Map((library.data?.matches ?? []).map((match) => [match.key, match])), [library.data])
  const { artOf } = useMapArtwork(
    (library.data?.matches ?? []).flatMap((match) => (match.map ? [match.map] : [])),
    true,
  )
  const [mapSelList, setMapSelList] = usePersistentState<string[]>('matches.filters.maps', [])
  // '' | 'yes' | 'no'; a legacy boolean `true` from the old checkbox reads as 'yes'
  const [downloadedSelRaw, setDownloadedSel] = usePersistentState<string>('matches.filters.downloaded', '')
  const downloadedSel = downloadedSelRaw === 'yes' || (downloadedSelRaw as unknown) === true ? 'yes' : downloadedSelRaw === 'no' ? 'no' : ''
  // result/mode are multi-selects now; a legacy single string reads as a one-item set
  const [resultRaw, setResultList] = usePersistentState<unknown>('matches.filters.result', [])
  const [modeRaw, setModeList] = usePersistentState<unknown>('matches.filters.mode', '')
  const resultSel = useMemo(() => new Set(asList(resultRaw)), [resultRaw])
  const modeSel = useMemo(() => new Set(asList(modeRaw)), [modeRaw])
  const setResultSel = useCallback((next: ReadonlySet<string>) => setResultList([...next]), [setResultList])
  const setModeSel = useCallback((next: ReadonlySet<string>) => setModeList([...next]), [setModeList])
  const [dateFrom, setDateFrom] = usePersistentState<string>('matches.filters.date_from', '')
  const [dateTo, setDateTo] = usePersistentState<string>('matches.filters.date_to', '')
  const mapSel = useMemo(() => new Set(mapSelList), [mapSelList])
  const setMapSel = useCallback((next: ReadonlySet<string>) => setMapSelList([...next]), [setMapSelList])
  const mapOptions = useMemo(() => {
    const maps = new Set((library.data?.matches ?? []).map((match) => match.map).filter((map): map is string => Boolean(map)))
    return [...maps].sort().map((map) => ({ value: map, label: prettyMap(map) }))
  }, [library.data])
  const modeOptions = useMemo(() => {
    const kinds = new Set((library.data?.matches ?? []).map((match) => match.kind).filter((kind): kind is string => Boolean(kind)))
    // FACEIT is always offered: the provider can be connected later, and an
    // empty selection is cheaper than a filter that appears only after refresh
    return MATCH_KINDS.filter((kind) => kinds.has(kind) || kind === 'faceit')
  }, [library.data])
  const visibleMatches = useMemo(
    () =>
      (library.data?.matches ?? []).filter((match) => {
        if (mapSel.size && !(match.map && mapSel.has(match.map))) return false
        if (resultSel.size && !(match.result && resultSel.has(match.result))) return false
        if (modeSel.size && !(match.kind && modeSel.has(match.kind))) return false
        if (downloadedSel === 'yes' && match.demo_state !== 'downloaded') return false
        if (downloadedSel === 'no' && match.demo_state === 'downloaded') return false
        const day = match.played_at?.slice(0, 10) ?? ''
        if (dateFrom && (!day || day < dateFrom)) return false
        if (dateTo && (!day || day > dateTo)) return false
        return true
      }),
    [library.data, mapSel, resultSel, modeSel, downloadedSel, dateFrom, dateTo],
  )
  // the table stays usable at any history size: past the cap the filters narrow it
  const shownMatches = useMemo(() => visibleMatches.slice(0, MATCHES_CAP), [visibleMatches])
  const truncated = visibleMatches.length > MATCHES_CAP

  // drag & drop anywhere on the page imports demo files through the same upload path
  const [dragging, setDragging] = useState(false)
  const dragHasFiles = (event: DragEvent) => event.dataTransfer.types.includes('Files')
  const submitDropped = (event: DragEvent) => {
    const demos = Array.from(event.dataTransfer.files).filter((file) => DEMO_FILE_RE.test(file.name))
    if (demos.length && !upload.isPending) upload.mutate(demos)
  }
  const onDragEnter = (event: DragEvent) => {
    if (!dragHasFiles(event)) return
    event.preventDefault()
    setDragging(true)
  }
  const onDragOver = (event: DragEvent) => {
    if (dragHasFiles(event)) event.preventDefault()
  }
  const onDragLeave = (event: DragEvent) => {
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false)
  }
  const onDrop = (event: DragEvent) => {
    if (!dragHasFiles(event)) return
    event.preventDefault()
    setDragging(false)
    submitDropped(event)
  }

  return (
    <div className="matches-page" onDragEnter={onDragEnter} onDragOver={onDragOver} onDragLeave={onDragLeave} onDrop={onDrop}>
      <PageHeader
        title={t('nav_matches', 'Matches')}
        description={t('steam_matches_history', 'Steam match history and local demo library')}
        trailing={
          <MatchesHeaderActions
            helperReady={helperReady}
            faceitReady={faceitReady}
            faceitTitle={faceitTitle}
            refresh={refresh}
            faceitRefresh={faceitRefresh}
            upload={upload}
            t={t}
          />
        }
      />
      <ImportNotes helperReady={helperReady} status={importStatus.data} t={t} />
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
            resultSel={resultSel}
            setResultSel={setResultSel}
            modeOptions={modeOptions}
            modeSel={modeSel}
            setModeSel={setModeSel}
            downloadedSel={downloadedSel}
            setDownloadedSel={setDownloadedSel}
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
              <span>{library.data.ranks_pending && t('loading_match_ranks', 'Loading ranks…')}</span>
            </div>
            {truncated && (
              <p className="matches-note">
                {t('matches_truncated', 'Showing the first {shown} of {total} matches — narrow the list with the date and other filters.')
                  .replace('{shown}', String(MATCHES_CAP))
                  .replace('{total}', String(visibleMatches.length))}
              </p>
            )}
            <DataTable
              settingsKey="matches-list"
              payload={matchesPayload(shownMatches, t, language, library.data.benchmarks?.metrics?.rating?.bands)}
              renderCell={(column, row, text) =>
                column.k === 'map' ? (
                  <MapCell icon={artOf(byKey.get(row.k)?.map)?.icon} name={text} />
                ) : column.k === 'match_rank' ? (
                  (() => {
                    const match = byKey.get(row.k)
                    const level = match?.faceit?.level
                    return level != null ? (
                      <FaceitBadge level={level} icons={library.data?.faceit_icons} />
                    ) : (
                      <RankDisplay rank={match?.rank} rankImages={library.data?.rank_images} />
                    )
                  })()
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
                  return match ? <RowAction match={match} rowAction={rowAction} remove={remove} lang={language} t={t} /> : null
                },
              }}
            />
          </section>
        </>
      )}
      {dragging && (
        <div className="drop-overlay" aria-hidden="true">
          <div className="drop-overlay-card">{t('drop_demos', 'Drop demo files to import')}</div>
        </div>
      )}
    </div>
  )
}

// the library's own filters: map, result, mode and a date range, applied client-side
function LibraryFilters({
  mapOptions,
  mapSel,
  setMapSel,
  resultSel,
  setResultSel,
  modeOptions,
  modeSel,
  setModeSel,
  downloadedSel,
  setDownloadedSel,
  dateFrom,
  dateTo,
  setDateRange,
  t,
}: {
  mapOptions: { value: string; label: string }[]
  mapSel: ReadonlySet<string>
  setMapSel: (next: ReadonlySet<string>) => void
  resultSel: ReadonlySet<string>
  setResultSel: (next: ReadonlySet<string>) => void
  modeOptions: readonly string[]
  modeSel: ReadonlySet<string>
  setModeSel: (next: ReadonlySet<string>) => void
  downloadedSel: string
  setDownloadedSel: (value: string) => void
  dateFrom: string
  dateTo: string
  setDateRange: (from: string, to: string) => void
  t: Translate
}) {
  const datesActive = Boolean(dateFrom || dateTo)
  const active = mapSel.size + resultSel.size + modeSel.size + (downloadedSel ? 1 : 0) + (datesActive ? 1 : 0)
  const resultOptions = [
    { value: 'win', label: t('result_win', 'Win') },
    { value: 'loss', label: t('result_loss', 'Loss') },
    { value: 'tie', label: t('result_tie', 'Tie') },
  ]
  const modeOpts = modeOptions.map((kind) => ({ value: kind, label: t(`kind_${kind}`, kind) }))
  const downloadedOptions = [
    { value: '', label: t('all', 'All') },
    { value: 'yes', label: t('flt_downloaded', 'Downloaded') },
    { value: 'no', label: t('flt_not_downloaded', 'Not downloaded') },
  ]
  const picked = (options: { value: string; label: string }[], value: string) => options.find((option) => option.value === value)?.label ?? ''
  return (
    <div className="filter-bar matches-filter-bar">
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
      {mapOptions.length > 0 && (
        <FilterSelect label={t('flt_map', 'Map')} count={mapSel.size}>
          <StateCheckList options={mapOptions} selected={mapSel} onChange={setMapSel} />
        </FilterSelect>
      )}
      <FilterSelect label={t('mflt_result', 'Result')} count={resultSel.size}>
        <StateCheckList options={resultOptions} selected={resultSel} onChange={setResultSel} />
      </FilterSelect>
      {modeOptions.length > 1 && (
        <FilterSelect label={t('match_mode', 'Mode')} count={modeSel.size}>
          <StateCheckList options={modeOpts} selected={modeSel} onChange={setModeSel} />
        </FilterSelect>
      )}
      <FilterSelect label={`${t('flt_demo', 'Demo')}${downloadedSel ? ` · ${picked(downloadedOptions, downloadedSel)}` : ''}`}>
        <ChoiceList name="matches-downloaded" options={downloadedOptions} value={downloadedSel} onChange={setDownloadedSel} />
      </FilterSelect>
      <Button
        className="filter-reset"
        disabled={!active}
        onClick={() => {
          setMapSel(new Set())
          setResultSel(new Set())
          setModeSel(new Set())
          setDownloadedSel('')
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
    match_rank: match.faceit?.level ?? match.rank?.new ?? null,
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
