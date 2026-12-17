import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { PageHeader } from '../components/PageHeader'
import { JobProgress } from '../components/JobProgress'
import { useTranslations } from '../lib/i18n'

type SettingsData = {
  accounts: { steam_id64: string; replays_dir: string }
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

export function SettingsPage() {
  const client = useQueryClient()
  const { t } = useTranslations()
  const query = useQuery({ queryKey: ['settings'], queryFn: () => api<SettingsData>('/api/settings') })
  const importStatus = useQuery({ queryKey: ['import-status'], queryFn: () => api<ImportStatus>('/api/import/status') })
  const [helperJob, setHelperJob] = useState<string | null>(null)
  const installHelper = useMutation({
    mutationFn: () => api<{ job_id: string }>('/api/import/helper/install', { method: 'POST' }),
    onSuccess: (result) => setHelperJob(result.job_id),
  })
  const [steamId, setSteamId] = useState('')
  const [replaysDir, setReplaysDir] = useState('')
  useEffect(() => {
    if (query.data) {
      setSteamId(query.data.accounts.steam_id64)
      setReplaysDir(query.data.accounts.replays_dir)
    }
  }, [query.data?.accounts.steam_id64, query.data?.accounts.replays_dir])

  const [downloads, setDownloads] = useState<Record<string, Target>>({})
  useEffect(() => {
    if (query.data) setDownloads(query.data.downloads)
  }, [query.data?.downloads])
  const account = steamId || query.data?.active_steam_id64 || ''
  const target: Target = downloads[account] ?? { mode: 'replays', dir: '' }
  const setTarget = (next: Target) => setDownloads({ ...downloads, [account]: next })

  const save = useMutation({
    mutationFn: () =>
      api('/api/settings/accounts', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ steam_id64: steamId.trim(), replays_dir: replaysDir.trim(), downloads }),
      }),
    onSuccess: () => {
      // the profile decides whose statistics the other pages show
      for (const key of ['settings', 'dashboard', 'library', 'match']) client.invalidateQueries({ queryKey: [key] })
    },
  })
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

  return (
    <>
      <PageHeader title={t('settings', 'Settings')} description={t('settings_caption', 'Local account, storage and analysis settings')} />
      {query.isLoading && <div className="state-panel">Loading settings…</div>}
      {query.error && <div className="state-panel state-error">{query.error.message}</div>}
      {query.data && (
        <>
          <section className="settings-section">
            <div className="section-heading">
              <h2>{t('steam_account', 'Steam account')}</h2>
              <span>{t('stored_locally', 'Stored locally')}</span>
            </div>
            <div className="settings-form">
              {(query.data.local_accounts.length > 0 || steamId) && (
                <label>
                  {t('steam_account_pick', 'Account on this PC')}
                  <select value={steamId} onChange={(event) => setSteamId(event.target.value)}>
                    <option value="">{t('steam_account_auto', 'Auto: the account Steam uses now')}</option>
                    {query.data.local_accounts.map((item) => (
                      <option key={item.steam_id64} value={item.steam_id64}>
                        {item.name}
                        {item.steam_id64 === query.data.active_steam_id64 ? ' ●' : ''}
                      </option>
                    ))}
                    {steamId && !query.data.local_accounts.some((item) => item.steam_id64 === steamId) && (
                      <option value={steamId}>{t('steam_account_custom', 'Custom SteamID64')}</option>
                    )}
                  </select>
                </label>
              )}
              {((importStatus.data && importStatus.data.replays_dirs.length === 0) || importStatus.isError) && (
                <label>
                  {t('replays_folder', 'CS2 replays folder')}
                  <input
                    value={replaysDir}
                    onChange={(event) => setReplaysDir(event.target.value)}
                    placeholder={t('replays_folder_hint', 'Leave empty to use the Steam default folder')}
                  />
                </label>
              )}
              {account && (
                <label>
                  {t('download_to', 'Download demos of this account to')}
                  <select value={target.mode} onChange={(event) => setTarget({ ...target, mode: event.target.value as Target['mode'] })}>
                    <option value="replays">{t('download_to_replays', 'CS2 replays folder (shared by all accounts)')}</option>
                    <option value="library">{t('download_to_library', 'AimAudit library')}</option>
                    <option value="custom">{t('download_to_custom', 'Another folder')}</option>
                  </select>
                </label>
              )}
              {account && target.mode === 'custom' && (
                <label>
                  {t('download_folder', 'Folder')}
                  <input value={target.dir} onChange={(event) => setTarget({ ...target, dir: event.target.value })} />
                </label>
              )}
              <div className="settings-actions">
                <button
                  className="primary-action"
                  disabled={save.isPending || (steamId.length > 0 && steamId.length !== 17)}
                  onClick={() => save.mutate()}
                >
                  {save.isPending ? t('saving', 'Saving…') : t('save_account_settings', 'Save account settings')}
                </button>
                {save.isSuccess && <span className="success-text">{t('saved', 'Saved')}</span>}
                {save.error && <span className="error-text">{save.error.message}</span>}
              </div>
            </div>
          </section>
          <section className="settings-section">
            <div className="section-heading">
              <h2>{t('analysis_defaults', 'Analysis defaults')}</h2>
              <span>{t('current_legacy_defaults', 'Current values')}</span>
            </div>
            <div className="settings-defaults">
              <SettingValue label={t('movement_threshold', 'Movement threshold')} value={`${query.data.analysis_defaults.thr} u/s`} />
              <SettingValue label={t('duel_window', 'Duel window')} value={`${query.data.analysis_defaults.window_s.toFixed(1)} s`} />
              <SettingValue label={t('safe_distance', 'Safe distance')} value={`${query.data.analysis_defaults.safe_dist} units`} />
              <SettingValue label={t('strict_distance', 'Strict distance')} value={`${query.data.analysis_defaults.strict_dist} units`} />
            </div>
            <p className="settings-note">
              {t(
                'settings_thresholds_note',
                'These values are read-only for now. Editing analysis thresholds in the new client is not connected yet.',
              )}
            </p>
          </section>
          <section className="settings-section">
            <div className="section-heading">
              <h2>{t('storage', 'Storage')}</h2>
              <span>
                {query.data.storage.fallback ? t('fallback_data_dir', 'Fallback data directory') : t('local_data_dir', 'Local data directory')}
              </span>
            </div>
            <div className="storage-path">{query.data.storage.data}</div>
            <div className="storage-grid">
              <SettingValue label={t('demo_files', 'Demo files')} value={formatBytes(query.data.storage.demos)} />
              <SettingValue
                label={t('linked_demos', 'Linked demos')}
                value={`${query.data.storage.linked_count} · ${formatBytes(query.data.storage.linked)}`}
              />
              <SettingValue label={t('parsed_cache', 'Parsed cache')} value={formatBytes(query.data.storage.parsed)} />
              <SettingValue label={t('unpacked_demos', 'Unpacked demos')} value={formatBytes(query.data.storage.unpacked)} />
              <SettingValue label={t('radar_assets', 'Radar assets')} value={formatBytes(query.data.storage.radars)} />
              <SettingValue label={t('weapon_icons', 'Weapon icons')} value={formatBytes(query.data.storage.icons)} />
            </div>
            <div className="settings-actions">
              <button
                disabled={clearCache.isPending}
                onClick={() => {
                  if (window.confirm(t('clear_parsed_cache_confirm', 'Clear parsed and unpacked caches? Your demo files will remain.')))
                    clearCache.mutate()
                }}
              >
                {clearCache.isPending ? t('clearing', 'Clearing…') : t('clear_analysis_cache', 'Clear analysis cache')}
              </button>
              <button
                disabled={clearIcons.isPending}
                onClick={() => {
                  if (window.confirm(t('clear_icons_confirm', 'Delete downloaded icons? They can be downloaded again.'))) clearIcons.mutate()
                }}
              >
                {clearIcons.isPending ? t('clearing', 'Clearing…') : t('clear_icons', 'Clear icons')}
              </button>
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
              {(clearCache.error || clearIcons.error) && <span className="error-text">{(clearCache.error ?? clearIcons.error)?.message}</span>}
            </div>
          </section>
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
              <button className="primary-action" disabled={installHelper.isPending} onClick={() => installHelper.mutate()}>
                {installHelper.isPending ? t('refreshing', 'Starting…') : t('install_steam_helper', 'Install Steam helper')}
              </button>
            )}
            {installHelper.error && <p className="error-text">{installHelper.error.message}</p>}
            {helperJob && (
              <JobProgress
                jobId={helperJob}
                onFinished={(job) => {
                  client.invalidateQueries({ queryKey: ['import-status'] })
                  if (job.status === 'succeeded') setHelperJob(null)
                }}
              />
            )}
            {importStatus.data?.replays_dirs.map((path) => (
              <div className="storage-path" key={path}>
                {path}
              </div>
            ))}
          </section>
          <section className="settings-section">
            <div className="section-heading">
              <h2>{t('privacy', 'Privacy')}</h2>
              <span>{query.data.offline ? t('offline_enabled', 'Offline mode enabled') : t('network_available', 'Network available')}</span>
            </div>
            <p className="settings-note">
              {t(
                'privacy_note',
                'Demo parsing and analysis run locally. Network requests start only after an explicit action, such as importing a Steam match or downloading a demo.',
              )}
            </p>
          </section>
        </>
      )}
    </>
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
