"""Read-only library API; mutations/import are added with the job service phase."""

from fastapi import APIRouter, Request, Response
from fastapi.responses import Response as RawResponse

import store
from server.schemas import LibraryResponse
from server.services.library import library_snapshot

router = APIRouter(prefix="/api/library")


@router.get("", response_model=LibraryResponse)
def library(request: Request, response: Response, account: str | None = None):
    from server.services import faceit as faceit_svc
    from server.services.library_ranks import schedule
    from server.viewmodels.tables import _rank_images

    pending = schedule(request.app.state.jobs, store.list_demos())
    matches, signature = library_snapshot()
    # an explicit account filters; "all" shows everything. With nothing chosen,
    # resolve like /api/accounts does: stored → configured → the running Steam account.
    accounts_cfg = store.read_accounts()
    selected = (account or "").strip() or str(accounts_cfg.get("active_account") or "").strip()
    if not selected:
        selected = str(accounts_cfg.get("steam_id64") or "").strip()
    if not selected:
        from sources.accounts import active_steam_id64

        selected = active_steam_id64()
    if selected and selected != "all":
        # rows whose account is not known yet stay visible under every account
        matches = [m for m in matches if m.account in (None, selected)]
    etag = f'"{signature}:{selected or "all"}"'
    response.headers["ETag"] = etag
    response.headers["X-Data-Version"] = signature
    response.headers["Cache-Control"] = "no-cache"
    if not pending and request.headers.get("if-none-match") == etag:
        return RawResponse(
            status_code=304,
            headers={"ETag": etag, "X-Data-Version": signature, "Cache-Control": "no-cache"},
        )
    return LibraryResponse(
        matches=matches,
        count=len(matches),
        signature=signature,
        benchmarks=store.read_benchmarks(),
        rank_images=_rank_images({str(i): m.rank for i, m in enumerate(matches) if m.rank}),
        faceit_icons=faceit_svc.rank_icons(
            {m.faceit["level"] for m in matches if m.faceit and m.faceit.get("level") is not None}
        ),
        ranks_pending=pending,
    )


@router.delete("/{demo_id}")
def delete_library_demo(demo_id: str):
    import store
    from server.services.library import invalidate_library
    from server.viewmodels.dashboard import invalidate_dashboard_cache
    from server.viewmodels.match import invalidate_match_cache

    if store.get_demo(demo_id) is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Demo not found in the library")
    freed = store.delete_demo(demo_id)
    invalidate_library()
    invalidate_dashboard_cache()
    invalidate_match_cache()
    return {"freed_bytes": freed, "demo_id": demo_id}


@router.delete("")
def delete_library():
    import store
    from server.services.library import invalidate_library
    from server.viewmodels.dashboard import invalidate_dashboard_cache
    from server.viewmodels.match import invalidate_match_cache

    freed = store.delete_all_demos()
    invalidate_library()
    invalidate_dashboard_cache()
    invalidate_match_cache()
    return {"freed_bytes": freed}
