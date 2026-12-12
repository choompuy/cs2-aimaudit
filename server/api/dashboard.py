"""Dashboard bundle endpoints. Tabs are projections of one cached bundle;
/recompute fills the per-match summaries the bundle still lists as pending."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request

from server.api.filters import _filter_spec
from server.schemas import FilterSpec
from server.viewmodels.dashboard import build_dashboard_bundle, dashboard_tab as project_tab
from server.viewmodels.localization import localize_dashboard_bundle

router = APIRouter(prefix="/api/dashboard")
DashboardTab = Literal["overview", "aim", "duels", "movement", "utility", "impact", "maps", "progress"]


@router.get("/bundle")
def dashboard_bundle(spec: FilterSpec = Depends(_filter_spec), lang: str = "en"):
    return localize_dashboard_bundle(build_dashboard_bundle(spec), lang)


@router.post("/recompute")
def dashboard_recompute(request: Request, spec: FilterSpec = Depends(_filter_spec)):
    bundle = build_dashboard_bundle(spec)
    if not bundle.get("player") or not bundle.get("pending"):
        return {"job_id": None}
    try:
        job_id = request.app.state.stats_queue.start(request.app.state.jobs, bundle["pending"], bundle["player"])
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Job service is unavailable") from exc
    return {"job_id": job_id}


@router.get("/{tab}")
def dashboard_tab(tab: DashboardTab, spec: FilterSpec = Depends(_filter_spec), lang: str = "en"):
    return project_tab(localize_dashboard_bundle(build_dashboard_bundle(spec), lang), tab)
