import { useCallback, useEffect, useState } from 'react'
import { prettyMap } from '../lib/cells'
import { Icon } from './Icon'
import { fmtBytes } from '../lib/fmt'
import { isDownloadJob, isJobActive, jobKindLabel, useJobs, type JobData } from '../lib/jobs'
import { useTranslations, type Translate } from '../lib/i18n'

const FINISHED_WINDOW_MS = 20_000
const TOAST_TTL_MS: Record<string, number> = { succeeded: 5_000, failed: 15_000, cancelled: 5_000 }

function toastTone(job: JobData): 'success' | 'error' | 'info' {
  if (job.status === 'succeeded') return 'success'
  if (job.status === 'failed') return 'error'
  return 'info'
}

function toastTitle(job: JobData, t: Translate): string {
  if (job.status === 'succeeded') return t('job_toast_success', 'Success')
  if (job.status === 'failed') return t('job_toast_error', 'Error')
  return t('job_cancelled', 'Cancelled')
}

/** The useful line under the kind: the failure reason, or the job's result
 * payload rendered as text (match count, demo name+size, helper file). */
function toastDetail(job: JobData, t: Translate): string | null {
  if (job.error) return job.error
  const result = job.result as Record<string, unknown> | null | undefined
  if (!result || typeof result !== 'object') return null
  if (typeof result.count === 'number') return t('job_result_count', '{n} matches').replace('{n}', String(result.count))
  if (typeof result.name === 'string') {
    const size = typeof result.size === 'number' ? ` · ${fmtBytes(result.size)}` : ''
    return `${result.name}${size}`
  }
  if (typeof result.file === 'string') return result.file
  if (typeof result.version === 'string') return `v${result.version}`
  return null
}

function JobToast({ job, onClose }: { job: JobData; onClose: () => void }) {
  const { t } = useTranslations()

  // finished jobs fade out on their own; failures linger a bit longer
  useEffect(() => {
    const timer = setTimeout(onClose, TOAST_TTL_MS[job.status] ?? 5_000)
    return () => clearTimeout(timer)
  }, [job.status, onClose])

  const detail = toastDetail(job, t)
  return (
    <div className={`job-toast ${toastTone(job)}`}>
      <button type="button" className="job-toast-close" onClick={onClose} aria-label={t('job_dismiss', 'Dismiss')}>
        <Icon name="x" size={12} />
      </button>
      <strong className="job-toast-status">{toastTitle(job, t)}</strong>
      <span className="job-toast-kind">
        {jobKindLabel(job, t)}
        {job.title ? ` · ${prettyMap(job.title)}` : ''}
      </span>
      {detail && <span className="job-toast-msg">{detail}</span>}
    </div>
  )
}

/** Outcome notifications for every non-download job (refreshes, imports,
 * rank/stat recomputes): they only appear once the job reaches a final state —
 * while it runs, the triggering button shows the pending state instead. */
export function JobToasts() {
  const [dismissed, setDismissed] = useState<ReadonlySet<string>>(new Set())
  const query = useJobs()
  const jobs = (query.data?.jobs ?? []).filter((job) => !isDownloadJob(job) && !dismissed.has(job.id) && !isJobActive(job))

  const now = Date.now()
  const visible = jobs.filter((job) => now - job.updated_at * 1000 <= FINISHED_WINDOW_MS)

  const close = useCallback((jobId: string) => setDismissed((prev) => new Set(prev).add(jobId)), [])

  if (!visible.length) return null

  return (
    <div className="job-toasts">
      {visible.map((job) => (
        <JobToast key={job.id} job={job} onClose={() => close(job.id)} />
      ))}
    </div>
  )
}
