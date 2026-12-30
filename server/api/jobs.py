"""Polling and cancellation for explicit background import jobs."""

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/api/jobs")


@router.get("")
def list_jobs(request: Request):
    return {"jobs": request.app.state.jobs.list()}


@router.get("/{job_id}")
def get_job(job_id: str, request: Request):
    job = request.app.state.jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found or expired")
    return job


@router.post("/{job_id}/cancel")
def cancel_job(job_id: str, request: Request):
    if not request.app.state.jobs.cancel(job_id):
        raise HTTPException(status_code=409, detail="Job cannot be cancelled")
    return {"job_id": job_id, "cancel_requested": True}


@router.post("/{job_id}/pause")
def pause_job(job_id: str, request: Request):
    if not request.app.state.jobs.pause(job_id):
        raise HTTPException(status_code=409, detail="Job cannot be paused")
    return {"job_id": job_id, "paused": True}


@router.post("/{job_id}/resume")
def resume_job(job_id: str, request: Request):
    if not request.app.state.jobs.resume(job_id):
        raise HTTPException(status_code=409, detail="Job is not paused")
    return {"job_id": job_id, "paused": False}


@router.post("/{job_id}/retry")
def retry_job(job_id: str, request: Request):
    if not request.app.state.jobs.retry(job_id):
        raise HTTPException(status_code=409, detail="Job cannot be retried")
    return {"job_id": job_id, "status": "queued"}
