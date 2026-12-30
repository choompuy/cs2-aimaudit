import { Button, Input, Select } from '../components/Controls'
import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { useAppStore } from '../store/app'
import { PageHeader } from '../components/PageHeader'
import { useTranslations } from '../lib/i18n'
import { isJobActive, useJobs } from '../lib/jobs'

type SettingsData = {
  accounts: { steam_id64: string; replays_dir: string; faceit_api_key?: string; faceit_limit?: number }
  local_accounts: { steam_id64: string; name: string }[]
  active_steam_id64: string
  downloads: Record<string, Target>
  storage: {
    data: string
    fallback: boolean
    demos: number
    linked_count: number
    linked: number
    parsed: number
    unpacked: number
    radars: number
    icons: number
    map_artwork: number
  }
  offline: boolean
  analysis_defaults: { thr: number; window_s: number; safe_dist: number; strict_dist: number }
}
type Target = { mode: 'replays' | 'library' | 'custom'; dir: string }
type ImportStatus = {
  helper_installed: boolean
  helper_version: string
  replays_dirs: string[]
  steam_id64_configured: boolean
}

function useImportStatus() {
  return useQuery({ queryKey: ['import-status'], queryFn: () => api<ImportStatus>('/api/import/status') })
}

export function SettingsPage() {
  const { t } = useTranslations()
  const query = useQuery({ queryKey: ['settings'], queryFn: () => api<SettingsData>('/api/settings') })
  return (
    <>
      <PageHeader title={t('settings', 'Settings')} description={t('settings_caption', 'Local account, storage and analysis settings')} />
      {query.isLoading && <div className="state-panel">Loading settings…</div>}
      {query.error && <div className="state-panel state-error">{query.error.message}</div>}
      {query.data && (
        <>
          <LanguageSection />
          <AccountSection data={query.data} />
          <AnalysisDefaultsSection data={query.data} />
          <StorageSection data={query.data} />
          <SteamIntegrationSection />
          <PrivacySection data={query.data} />
        </>
      )}
    </>
  )
}

function LanguageSection() {
  const language = useAppStore((state) => state.language)
  const setLanguage = useAppStore((state) => state.setLanguage)
  const { t } = useTranslations()
  return (
    <section className="settings-section">
      <div className="section-heading">
        <h2>{t('language', 'Language')}</h2>
      </div>
      <div className="settings-form">
        <label>
          {t('language', 'Language')}
          <Select value={language} onChange={(event) => setLanguage(event.target.value as 'en' | 'ru')}>
            <option value="en">English</option>
            <option value="ru">Русский</option>
          </Select>
        </label>
      </div>
    </section>
  )
}

// the profile, where its demos go and the replays folder
function AccountSection({ data }: { data: SettingsData }) {
  const client = useQueryClient()
  const { t } = useTranslations()
  const importStatus = useImportStatus()
  const [steamId, setSteamId] = useState('')
  const [replaysDir, setReplaysDir] = useState('')
  const [faceitKey, setFaceitKey] = useState('')
  const [faceitLimit, setFaceitLimit] = useState(30)
  useEffect(() => {
    setSteamId(data.accounts.steam_id64)
    setReplaysDir(data.accounts.replays_dir)
    setFaceitKey(data.accounts.faceit_api_key ?? '')
    setFaceitLimit(data.accounts.faceit_limit ?? 30)
  }, [data.accounts.steam_id64, data.accounts.replays_dir, data.accounts.faceit_api_key, data.accounts.faceit_limit])

  const [downloads, setDownloads] = useState<Record<string, Target>>({})
  useEffect(() => {
    setDownloads(data.downloads)
  }, [data.downloads])
  const account = steamId || data.active_steam_id64 || ''
  const target: Target = downloads[account] ?? { mode: 'replays', dir: '' }
  const setTarget = (next: Target) => setDownloads({ ...downloads, [account]: next })

  const save = useMutation({
    mutationFn: () =>
      api('/api/settings/accounts', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          steam_id64: steamId.trim(),
          replays_dir: replaysDir.trim(),
          downloads,
          faceit_api_key: faceitKey.trim(),
          faceit_limit: faceitLimit,
        }),
      }),
    onSuccess: () => {
      // the profile decides whose statistics the other pages show
      for (const key of ['settings', 'dashboard', 'library', 'match']) client.invalidateQueries({ queryKey: [key] })
    },
  })
  return (
    <section className="settings-section">
      <div className="section-heading">
        <h2>{t('steam_account', 'Steam account')}</h2>
        <span>{t('stored_locally', 'Stored locally')}</span>
      </div>
      <div className="settings-form">
        {(data.local_accounts.length > 0 || steamId) && (
          <label>
            {t('steam_account_pick', 'Account on this PC')}
            <Select value={steamId} onChange={(event) => setSteamId(event.target.value)}>
              <option value="">{t('steam_account_auto', 'Auto: the account Steam uses now')}</option>
              {data.local_accounts.map((item) => (
                <option key={item.steam_id64} value={item.steam_id64}>
                  {item.name}
                  {item.steam_id64 === data.active_steam_id64 ? ' ●' : ''}
                </option>
              ))}
              {steamId && !data.local_accounts.some((item) => item.steam_id64 === steamId) && (
                <option value={steamId}>{t('steam_account_custom', 'Custom SteamID64')}</option>
              )}
            </Select>
          </label>
        )}
        {((importStatus.data && importStatus.data.replays_dirs.length === 0) || importStatus.isError) && (
          <label>
            {t('replays_folder', 'CS2 replays folder')}
            <Input
              value={replaysDir}
              onChange={(event) => setReplaysDir(event.target.value)}
              placeholder={t('replays_folder_hint', 'Leave empty to use the Steam default folder')}
            />
          </label>
        )}
        {account && (
          <label>
            {t('download_to', 'Download demos of this account to')}
            <Select value={target.mode} onChange={(event) => setTarget({ ...target, mode: event.target.value as Target['mode'] })}>
              <option value="replays">{t('download_to_replays', 'CS2 replays folder (shared by all accounts)')}</option>
              <option value="library">{t('download_to_library', 'AimAudit library')}</option>
              <option value="custom">{t('download_to_custom', 'Another folder')}</option>
            </Select>
          </label>
        )}
        {account && target.mode === 'custom' && (
          <label>
            {t('download_folder', 'Folder')}
            <Input value={target.dir} onChange={(event) => setTarget({ ...target, dir: event.target.value })} />
          </label>
        )}
        <label>
          {t('faceit_api_key', 'FACEIT API key')}
          <Input
            type="password"
            value={faceitKey}
            onChange={(event) => setFaceitKey(event.target.value)}
            placeholder={t('faceit_api_key_placeholder', 'Optional — enables FACEIT match history')}
            autoComplete="off"
          />
        </label>
        <label>
          {t('faceit_history_limit', 'FACEIT history limit')}
          <Select value={String(faceitLimit)} onChange={(event) => setFaceitLimit(Number(event.target.value))}>
            <option value="30">30</option>
            <option value="60">60</option>
            <option value="90">90</option>
          </Select>
        </label>
        <p className="settings-note">
          {t('faceit_api_key_hint', 'Get a key at')}{' '}
          <a href="https://developers.faceit.com" target="_blank" rel="noreferrer">
            developers.faceit.com
          </a>{' '}
          {t(
            'faceit_api_key_hint_2',
            '— sign in with your FACEIT account, open your app and copy the API key. Stored in accounts.json on this machine only.',
          )}
        </p>
        <div className="settings-actions">
          <Button
            variant="primary"
            className="primary-action"
            disabled={save.isPending || (steamId.length > 0 && steamId.length !== 17)}
            onClick={() => save.mutate()}
          >
            {save.isPending ? t('saving', 'Saving…') : t('save_account_settings', 'Save account settings')}
          </Button>
          {save.isSuccess && <span className="success-text">{t('saved', 'Saved')}</span>}
          {save.error && <span className="error-text">{save.error.message}</span>}
        </div>
      </div>
    </section>
  )
}

function AnalysisDefaultsSection({ data }: { data: SettingsData }) {
  const { t } = useTranslations()
  return (
    <section className="settings-section">
      <div className="section-heading">
        <h2>{t('analysis_defaults', 'Analysis defaults')}</h2>
        <span>{t('current_legacy_defaults', 'Current values')}</span>
      </div>
      <div className="settings-defaults">
        <SettingValue label={t('movement_threshold', 'Movement threshold')} value={`${data.analysis_defaults.thr} u/s`} />
        <SettingValue label={t('duel_window', 'Duel window')} value={`${data.analysis_defaults.window_s.toFixed(1)} s`} />
        <SettingValue label={t('safe_distance', 'Safe distance')} value={`${data.analysis_defaults.safe_dist} units`} />
        <SettingValue label={t('strict_distance', 'Strict distance')} value={`${data.analysis_defaults.strict_dist} units`} />
      </div>
      <p className="settings-note">
        {t('settings_thresholds_note', 'These values are read-only for now. Editing analysis thresholds in the new client is not connected yet.')}
      </p>
    </section>
  )
}

function StorageSection({ data }: { data: SettingsData }) {
  const client = useQueryClient()
  const { t } = useTranslations()
  const clearCache = useMutation({
    mutationFn: () => api<{ freed_bytes: number }>('/api/settings/cache/clear', { method: 'POST' }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ['settings'] })
      client.invalidateQueries({ queryKey: ['dashboard'] })
      client.invalidateQueries({ queryKey: ['library'] })
    },
  })
  const clearIcons = useMutation({
    mutationFn: () => api<{ freed_bytes: number }>('/api/settings/icons/clear', { method: 'POST' }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['settings'] }),
  })
  const clearArtwork = useMutation({
    mutationFn: () => api<{ freed_bytes: number }>('/api/settings/map-artwork/clear', { method: 'POST' }),
    onSuccess: () => {
      client.removeQueries({ queryKey: ['map-artwork'] })
      return client.invalidateQueries({ queryKey: ['settings'] })
    },
  })

  return (
    <section className="settings-section">
      <div className="section-heading">
        <h2>{t('storage', 'Storage')}</h2>
        <span>{data.storage.fallback ? t('fallback_data_dir', 'Fallback data directory') : t('local_data_dir', 'Local data directory')}</span>
      </div>
      <div className="storage-path">{data.storage.data}</div>
      <div className="storage-grid">
        <SettingValue label={t('demo_files', 'Demo files')} value={formatBytes(data.storage.demos)} />
        <SettingValue label={t('linked_demos', 'Linked demos')} value={`${data.storage.linked_count} · ${formatBytes(data.storage.linked)}`} />
        <SettingValue label={t('parsed_cache', 'Parsed cache')} value={formatBytes(data.storage.parsed)} />
        <SettingValue label={t('unpacked_demos', 'Unpacked demos')} value={formatBytes(data.storage.unpacked)} />
        <SettingValue label={t('radar_assets', 'Radar assets')} value={formatBytes(data.storage.radars)} />
        <SettingValue label={t('weapon_icons', 'Weapon icons')} value={formatBytes(data.storage.icons)} />
        <SettingValue label={t('map_artwork', 'Map artwork')} value={formatBytes(data.storage.map_artwork)} />
      </div>
      <div className="settings-actions">
        <Button
          disabled={clearCache.isPending}
          onClick={() => {
            if (window.confirm(t('clear_parsed_cache_confirm', 'Clear parsed and unpacked caches? Your demo files will remain.'))) clearCache.mutate()
          }}
        >
          {clearCache.isPending ? t('clearing', 'Clearing…') : t('clear_analysis_cache', 'Clear analysis cache')}
        </Button>
        <Button
          disabled={clearIcons.isPending}
          onClick={() => {
            if (window.confirm(t('clear_icons_confirm', 'Delete downloaded icons? They can be downloaded again.'))) clearIcons.mutate()
          }}
        >
          {clearIcons.isPending ? t('clearing', 'Clearing…') : t('clear_icons', 'Clear icons')}
        </Button>
        <Button
          disabled={clearArtwork.isPending}
          onClick={() => {
            if (window.confirm(t('clear_map_artwork_confirm', 'Delete downloaded map artwork? It is downloaded again on the next start.')))
              clearArtwork.mutate()
          }}
        >
          {clearArtwork.isPending ? t('clearing', 'Clearing…') : t('clear_map_artwork', 'Clear map artwork')}
        </Button>
        {clearCache.isSuccess && (
          <span className="success-text">
            {t('freed', 'Freed')} {formatBytes(clearCache.data.freed_bytes)}
          </span>
        )}
        {clearIcons.isSuccess && (
          <span className="success-text">
            {t('freed', 'Freed')} {formatBytes(clearIcons.data.freed_bytes)}
          </span>
        )}
        {clearArtwork.isSuccess && (
          <span className="success-text">
            {t('freed', 'Freed')} {formatBytes(clearArtwork.data.freed_bytes)}
          </span>
        )}
        {(clearCache.error || clearIcons.error || clearArtwork.error) && (
          <span className="error-text">{(clearCache.error ?? clearIcons.error ?? clearArtwork.error)?.message}</span>
        )}
      </div>
    </section>
  )
}

function SteamIntegrationSection() {
  const client = useQueryClient()
  const { t } = useTranslations()
  const importStatus = useImportStatus()
  const installHelper = useMutation({
    mutationFn: () => api<{ job_id: string }>('/api/import/helper/install', { method: 'POST' }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['jobs'] }),
  })
  // the install keeps running after the POST returns; keep the button busy
  // until the job itself reaches a final state
  const jobs = useJobs().data?.jobs ?? []
  const helperBusy = jobs.some((job) => job.kind === 'install_helper' && isJobActive(job))
  const busy = installHelper.isPending || helperBusy
  return (
    <section className="settings-section">
      <div className="section-heading">
        <h2>{t('steam_integration', 'Steam integration')}</h2>
        <span>
          {importStatus.data?.helper_installed
            ? t('helper_installed', 'Helper {version} installed').replace('{version}', importStatus.data.helper_version)
            : t('helper_not_installed', 'Helper not installed')}
        </span>
      </div>
      <p className="settings-note">
        {t(
          'steam_helper_info',
          'The helper communicates with the running Steam client. It is installed only after you request it; AimAudit does not collect your Steam password.',
        )}
      </p>
      {importStatus.error && <p className="error-text">{importStatus.error.message}</p>}
      {importStatus.data && !importStatus.data.helper_installed && (
        <Button variant="primary" className="primary-action" disabled={busy} onClick={() => installHelper.mutate()}>
          {installHelper.isPending
            ? t('refreshing', 'Starting…')
            : helperBusy
              ? t('job_running', 'Running')
              : t('install_steam_helper', 'Install Steam helper')}
        </Button>
      )}
      {installHelper.error && <p className="error-text">{installHelper.error.message}</p>}
      {importStatus.data?.replays_dirs.map((path) => (
        <div className="storage-path" key={path}>
          {path}
        </div>
      ))}
    </section>
  )
}

function PrivacySection({ data }: { data: SettingsData }) {
  const { t } = useTranslations()
  return (
    <section className="settings-section">
      <div className="section-heading">
        <h2>{t('privacy', 'Privacy')}</h2>
        <span>{data.offline ? t('offline_enabled', 'Offline mode enabled') : t('network_available', 'Network available')}</span>
      </div>
      <p className="settings-note">
        {t(
          'privacy_note',
          'Demo parsing and analysis run locally. Network requests start only after an explicit action, such as importing a Steam match or downloading a demo.',
        )}
      </p>
    </section>
  )
}

function SettingValue({ label, value }: { label: string; value: string }) {
  return (
    <div className="setting-value">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  )
}
function formatBytes(value: number): string {
  if (!value) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const power = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1)
  return `${(value / 1024 ** power).toFixed(power ? 1 : 0)} ${units[power]}`
}
