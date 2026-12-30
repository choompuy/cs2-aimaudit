import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import type { Translate } from './i18n'

export type JobData = {
  id: string
  kind: string
  status: 'queued' | 'running' | 'succeeded' | 'cancelled' | 'failed'
  progress: number
  progress_done?: number | null
  progress_total?: number | null
  progress_unit?: string | null
  paused?: boolean
  message: string
  error: string | null
  title?: string | null
  result?: unknown
  created_at: number
  updated_at: number
}

export const JOB_KIND_LABELS: Record<string, [string, string]> = {
  download_demo: ['job_kind_download', 'Downloading demo'],
  refresh_matches: ['job_kind_refresh_steam', 'Refreshing Steam matches'],
  refresh_faceit: ['job_kind_refresh_faceit', 'Refreshing FACEIT matches'],
  import_local_demo: ['job_kind_import', 'Importing demo'],
  install_helper: ['job_kind_helper', 'Installing Steam helper'],
  'library-ranks': ['job_kind_ranks', 'Loading match ranks'],
  'dashboard-stats': ['job_kind_stats', 'Computing stats'],
}

const ACTIVE = new Set(['queued', 'running'])
// only these report a real fraction; refresh/install jobs jump 0 -> 1
const PROGRESS_KINDS = new Set(['download_demo', 'library-ranks', 'dashboard-stats'])
// these poll the cancel gate in a loop, so the pause gate actually stalls them
const PAUSABLE_KINDS = new Set(['download_demo', 'library-ranks', 'dashboard-stats'])

export function isJobActive(job: JobData) {
  return ACTIVE.has(job.status)
}

export function jobHasProgress(job: JobData) {
  return PROGRESS_KINDS.has(job.kind)
}

export function isDownloadJob(job: JobData) {
  return job.kind === 'download_demo'
}

/** failed/cancelled jobs can be re-run: the server kept their work callback */
export function isJobRetryable(job: JobData) {
  return job.status === 'failed' || job.status === 'cancelled'
}

/** kinds whose work polls the gate between items/chunks can truly pause */
export function isJobPausable(job: JobData) {
  return isJobActive(job) && PAUSABLE_KINDS.has(job.kind)
}

export function jobKindLabel(job: JobData, t: Translate) {
  const entry = JOB_KIND_LABELS[job.kind]
  return entry ? t(entry[0], entry[1]) : job.kind
}

export function jobStatusLabel(job: JobData, t: Translate) {
  if (job.paused) return t('job_paused', 'Paused')
  if (job.status === 'running') return jobHasProgress(job) ? `${Math.round(job.progress * 100)}%` : t('job_running', 'Running')
  if (job.status === 'queued') return t('job_queued', 'Queued')
  if (job.status === 'succeeded') return t('job_done', 'Done')
  if (job.status === 'failed') return t('job_failed', 'Failed')
  return t('job_cancelled', 'Cancelled')
}

/** All background jobs; JobTray renders the downloads, JobToasts the rest. */
export function useJobs() {
  return useQuery({
    queryKey: ['jobs'],
    queryFn: () => api<{ jobs: JobData[] }>('/api/jobs'),
    refetchInterval: (current) => ((current.state.data?.jobs ?? []).some(isJobActive) ? 800 : 4000),
  })
}
