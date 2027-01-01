import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { prettyMap } from '../lib/cells'
import { fmtBytes } from '../lib/fmt'
import { isDownloadJob, isJobActive, isJobPausable, isJobRetryable, jobKindLabel, jobStatusLabel, useJobs, type JobData } from '../lib/jobs'
import { useMapArtwork, type MapArtwork } from '../lib/mapArtwork'
import { useTranslations, type Translate } from '../lib/i18n'
import { Button } from './Controls'
import { Icon } from './Icon'
import { ProgressBar } from './ProgressBar'

/** "de_mirage · 2025-12-30" -> the map part, and both lookup keys for artwork
 * (FACEIT names carry no de_ prefix, Valve ones do). */
function mapPart(title: string | null | undefined): string {
  return (title ?? '').split(' · ')[0].trim()
}

function mapKeys(map: string): string[] {
  const lower = map.toLowerCase()
  if (!lower) return []
  const bare = lower.replace(/^(?:de|cs|ar|dz|gd)_/, '')
  return [...new Set([lower, `de_${bare}`])]
}

function demoIdOf(job: JobData): string | null {
  const result = job.result as { demo_id?: unknown } | undefined
  return typeof result?.demo_id === 'string' && result.demo_id ? result.demo_id : null
}

/** One downloadable demo as a compact card: map thumbnail, name, progress and
 * sizes. A finished card links to the match it produced. */
function DownloadCard({
  job,
  art,
  t,
  onOpen,
  onCancel,
  onRetry,
  onPauseToggle,
  cancelPending,
  retryPending,
  pausePending,
}: {
  job: JobData
  art?: MapArtwork
  t: Translate
  onOpen: () => void
  onCancel: () => void
  onRetry: () => void
  onPauseToggle: () => void
  cancelPending: boolean
  retryPending: boolean
  pausePending: boolean
}) {
  const done = job.status === 'succeeded'
  const demoId = demoIdOf(job)
  const clickable = done && Boolean(demoId)
  const pct = Math.round(job.progress * 100)
  const name = prettyMap(job.title || 'Demo')
  const img = art?.icon
  const initial = name.trim().charAt(0).toUpperCase() || '·'

  let status: ReactNode
  if (done) {
    status = t('job_completed', 'Completed')
  } else if (job.paused) {
    status = t('job_paused', 'Paused')
  } else if (job.status === 'running') {
    status = `${pct}%`
  } else if (job.status === 'queued') {
    status = t('job_queued', 'Queued')
  } else if (job.status === 'failed') {
    status = t('job_failed', 'Failed')
  } else {
    status = t('job_cancelled', 'Cancelled')
  }

  let sizes: string | null = null
  if (job.progress_unit === 'bytes') {
    const total = job.progress_total
    const loaded = job.progress_done ?? 0
    sizes = total
      ? done
        ? fmtBytes(total)
        : t('job_size_of', '{done} of {total}').replace('{done}', fmtBytes(loaded)).replace('{total}', fmtBytes(total))
      : fmtBytes(loaded)
  }

  return (
    <li
      className={`job-dl${clickable ? ' clickable' : ''}${job.status === 'failed' ? ' failed' : ''}`}
      onClick={clickable ? onOpen : undefined}
      onKeyDown={
        clickable
          ? (event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault()
                onOpen()
              }
            }
          : undefined
      }
      role={clickable ? 'link' : undefined}
      tabIndex={clickable ? 0 : undefined}
    >
      <div className="job-dl-thumb" aria-hidden="true">
        {img ? <img src={img} alt="" /> : <span>{initial}</span>}
      </div>
      <div className="job-dl-main">
        <div className="job-dl-head">
          <span className="job-dl-name" title={name}>
            {name}
          </span>
          <span className={`job-dl-status${done ? ' done' : ''}${job.status === 'failed' ? ' failed' : ''}`}>{status}</span>
        </div>
        <ProgressBar value={pct} tone="secondary" animated={isJobActive(job) && !job.paused} label={name} />
        {(sizes || job.error || isJobActive(job) || isJobRetryable(job)) && (
          <div className="job-dl-foot">
            {job.error ? <span className="job-dl-error">{job.error}</span> : sizes ? <span className="job-dl-sizes">{sizes}</span> : <span />}
            <span className="job-dl-actions">
              {isJobPausable(job) && (
                <Button scale="sm" variant="ghost" disabled={pausePending} onClick={onPauseToggle}>
                  {job.paused ? t('job_resume', 'Resume') : t('job_pause', 'Pause')}
                </Button>
              )}
              {isJobRetryable(job) && (
                <Button scale="sm" variant="ghost" disabled={retryPending} onClick={onRetry}>
                  {t('job_retry', 'Retry')}
                </Button>
              )}
              {isJobActive(job) && (
                <Button scale="sm" variant="danger" disabled={cancelPending} onClick={onCancel}>
                  {t('job_cancel', 'Cancel')}
                </Button>
              )}
            </span>
          </div>
        )}
      </div>
    </li>
  )
}

/** Fixed tray (bottom-right) with one card per demo download; every other job
 * kind shows as a transient toast via JobToasts instead. */
export function JobTray() {
  const { t } = useTranslations()
  const client = useQueryClient()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [dismissed, setDismissed] = useState<ReadonlySet<string>>(new Set())
  const statuses = useRef(new Map<string, string>())

  const query = useJobs()
  const jobs = useMemo(() => (query.data?.jobs ?? []).filter(isDownloadJob), [query.data])

  // a job reaching a final state may have changed the library or dashboard —
  // refetch everything it could have touched, once per job
  useEffect(() => {
    let finished = false
    for (const job of jobs) {
      const previous = statuses.current.get(job.id)
      statuses.current.set(job.id, job.status)
      if (previous && previous !== job.status && !isJobActive(job)) finished = true
    }
    if (finished) {
      client.invalidateQueries({ queryKey: ['library'] })
      client.invalidateQueries({ queryKey: ['dashboard'] })
      client.invalidateQueries({ queryKey: ['import-status'] })
    }
  }, [jobs, client])

  const cancel = useMutation({
    mutationFn: (jobId: string) => api(`/api/jobs/${jobId}/cancel`, { method: 'POST' }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['jobs'] }),
  })
  const retry = useMutation({
    mutationFn: (jobId: string) => api(`/api/jobs/${jobId}/retry`, { method: 'POST' }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['jobs'] }),
  })
  const pauseToggle = useMutation({
    mutationFn: (job: JobData) => api(`/api/jobs/${job.id}/${job.paused ? 'resume' : 'pause'}`, { method: 'POST' }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['jobs'] }),
  })

  const mapArt = useMapArtwork(
    jobs.flatMap((job) => mapKeys(mapPart(job.title))),
    true,
  )
  const artFor = (job: JobData): MapArtwork | undefined =>
    mapKeys(mapPart(job.title))
      .map((key) => mapArt.artOf(key))
      .find((art) => art?.icon || art?.background)

  // finished download cards stay until cleared: a completed card links to its
  // match, a failed/cancelled one offers retry — they must not vanish mid-review
  const visible = jobs.filter((job) => isJobActive(job) || !dismissed.has(job.id))
  if (!visible.length) return null

  const active = visible.filter(isJobActive)
  const failed = visible.filter((job) => job.status === 'failed')
  const cancelledOnly = !active.length && !failed.length && visible.every((job) => job.status === 'cancelled')
  const headline = failed.length
    ? t('jobs_tray_failed', '{n} failed').replace('{n}', String(failed.length))
    : active.length === 1
      ? `${jobKindLabel(active[0], t)} · ${jobStatusLabel(active[0], t)}`
      : active.length > 1
        ? t('jobs_tray_active', '{n} in progress').replace('{n}', String(active.length))
        : cancelledOnly
          ? t('job_cancelled', 'Cancelled')
          : t('jobs_tray_done', 'Completed')

  const clearAll = () => setDismissed(new Set(visible.map((job) => job.id)))

  return (
    <div className={`job-tray${open ? ' open' : ''}${failed.length ? ' has-failed' : ''}`}>
      {open && (
        <ul className="job-tray-list">
          {visible.map((job) => (
            <DownloadCard
              key={job.id}
              job={job}
              art={artFor(job)}
              t={t}
              onOpen={() => {
                const demoId = demoIdOf(job)
                if (demoId) navigate(`/match/${encodeURIComponent(demoId)}/overview`)
              }}
              onCancel={() => cancel.mutate(job.id)}
              onRetry={() => {
                // the retried job keeps its id: un-dismiss it so the card reappears
                setDismissed((prev) => {
                  const next = new Set(prev)
                  next.delete(job.id)
                  return next
                })
                retry.mutate(job.id)
              }}
              onPauseToggle={() => pauseToggle.mutate(job)}
              cancelPending={cancel.isPending}
              retryPending={retry.isPending}
              pausePending={pauseToggle.isPending}
            />
          ))}
        </ul>
      )}
      <div className="job-tray-head">
        {!active.length && (
          <button
            type="button"
            className="job-tray-clear"
            onClick={clearAll}
            aria-label={t('job_clear_all', 'Clear')}
            title={t('job_clear_all', 'Clear')}
          >
            <Icon name="x" size={12} />
          </button>
        )}
        <button type="button" className="job-tray-pill" onClick={() => setOpen((value) => !value)} aria-expanded={open}>
          <span className="job-tray-title">{headline}</span>
          {active.length > 0 && <span className="job-tray-count">{active.length}</span>}
          <span className="job-tray-caret" aria-hidden="true" />
        </button>
      </div>
    </div>
  )
}
