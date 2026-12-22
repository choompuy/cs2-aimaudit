"""Dashboard bundle endpoints. Tabs are projections of one cached bundle;
/recompute fills the per-match summaries the bundle still lists as pending."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from server.api.filters import _filter_spec
from server.schemas import FilterSpec
from server.viewmodels.dashboard import build_dashboard_bundle, dashboard_tab as project_tab
from server.viewmodels.localization import localize_dashboard_bundle

router = APIRouter(prefix="/api/dashboard")
DashboardTab = Literal["overview", "aim", "duels", "movement", "utility", "impact", "maps", "progress"]


@router.get("/maps/images")
def dashboard_map_images(maps: str = Query(default="", max_length=6000), gallery: bool = False, icons_only: bool = False):
    from server.services.map_images import map_images

    return map_images(maps.split(","), gallery=gallery, icons_only=icons_only)


@router.get("/bundle")
def dashboard_bundle(
    spec: FilterSpec = Depends(_filter_spec),
    lang: str = "en",
    trends: str | None = Query(default=None, max_length=300),
    matches: bool = True,
):
    """`trends`: the metric ids whose per-match series the page draws (absent = all,
    empty = none); `matches`: the per-match table. The page asks for what it shows."""
    bundle = localize_dashboard_bundle(build_dashboard_bundle(spec), lang)
    if trends is None and matches:
        return bundle
    bundle = dict(bundle)
    if trends is not None and isinstance(bundle.get("trends"), dict):
        wanted = {item for item in trends.split(",") if item}
        bundle["trends"] = {key: rows for key, rows in bundle["trends"].items() if key in wanted}
    if not matches:
        bundle.pop("matches", None)
    return bundle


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
