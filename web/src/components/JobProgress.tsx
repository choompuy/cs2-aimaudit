import { Button } from './Controls'
import { ProgressBar } from './ProgressBar'
import { useEffect, useRef } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'

export type JobData = {
  id: string
  kind: string
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled'
  progress: number
  message: string
  error: string | null
  result: unknown
}

export function JobProgress({ jobId, onFinished }: { jobId: string; onFinished?: (job: JobData) => void }) {
  const client = useQueryClient()
  const finishedJob = useRef<string | null>(null)
  const query = useQuery({
    queryKey: ['job', jobId],
    queryFn: () => api<JobData>(`/api/jobs/${jobId}`),
    refetchInterval: (current) => {
      const status = current.state.data?.status
      return status === 'queued' || status === 'running' ? 700 : false
    },
  })
  const cancel = useMutation({
    mutationFn: () => api(`/api/jobs/${jobId}/cancel`, { method: 'POST' }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['job', jobId] }),
  })
  useEffect(() => {
    if (query.data && ['succeeded', 'failed', 'cancelled'].includes(query.data.status) && finishedJob.current !== query.data.id) {
      finishedJob.current = query.data.id
      onFinished?.(query.data)
    }
  }, [query.data, onFinished])
  if (query.error) return <div className="job-status error">{query.error.message}</div>
  if (!query.data) return <div className="job-status">Starting job…</div>
  const job = query.data
  return (
    <div className={`job-status ${job.status}`}>
      <div className="job-line">
        <span>{job.message}</span>
        <strong>{job.status === 'running' ? `${Math.round(job.progress * 100)}%` : job.status}</strong>
      </div>
      <ProgressBar value={job.progress * 100} animated label={job.message || 'Job progress'} />
      {job.error && <p>{job.error}</p>}
      {(job.status === 'queued' || job.status === 'running') && (
        <Button onClick={() => cancel.mutate()} disabled={cancel.isPending}>
          Cancel
        </Button>
      )}
    </div>
  )
}
