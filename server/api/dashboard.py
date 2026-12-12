"""Dashboard bundle endpoints. Tabs are projections of one cached bundle."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from server.api.filters import _filter_spec
from server.schemas import FilterSpec
from server.viewmodels.dashboard import build_dashboard_bundle
from server.viewmodels.localization import localize_dashboard_bundle

router = APIRouter(prefix="/api/dashboard")
DashboardTab = Literal["overview", "aim", "duels", "movement", "utility", "impact", "maps", "progress"]


@router.get("/bundle")
def dashboard_bundle(spec: FilterSpec = Depends(_filter_spec), lang: str = "en"):
    return localize_dashboard_bundle(build_dashboard_bundle(spec), lang)


@router.get("/{tab}")
def dashboard_tab(tab: DashboardTab, spec: FilterSpec = Depends(_filter_spec), lang: str = "en"):
    bundle = localize_dashboard_bundle(build_dashboard_bundle(spec), lang)
    if tab not in bundle["tabs"]:
        raise HTTPException(status_code=404, detail="Dashboard tab not found")
    return bundle["tabs"][tab]
