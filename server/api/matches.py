"""Read-only match analysis endpoints."""

from __future__ import annotations

import asyncio
import traceback
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request

import core
import store
from server.schemas import MatchFilterSpec
from server.services.cache import TTLCache
from server.viewmodels.dashboard import _clean
from server.viewmodels.match import build_match_bundle

router = APIRouter(prefix="/api/matches")


_movement_cache = TTLCache(maxsize=16, ttl=600)


def _match_filter(
    side: str = "All",
    round_from: int | None = Query(default=None, ge=1),
    round_to: int | None = Query(default=None, ge=1),
    weapons: Annotated[list[str] | None, Query()] = None,
    classes: Annotated[list[str] | None, Query()] = None,
    results: Annotated[list[str] | None, Query()] = None,
    distance_min: float | None = Query(default=None, ge=0),
    distance_max: float | None = Query(default=None, ge=0),
) -> MatchFilterSpec:
    return MatchFilterSpec(
        side=side, round_from=round_from, round_to=round_to,
        weapons=tuple(weapons or ()), classes=tuple(classes or ()),
        results=tuple(results or ()), distance_min=distance_min,
        distance_max=distance_max,
    )


async def _load_demo(request: Request, demo_id: str):
    try:
        future = request.app.state.demo_cache.submit(demo_id)
        return await asyncio.wrap_future(future)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Demo not found in the library") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=410, detail="Demo file is missing") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Demo loader is unavailable") from exc
    except Exception as exc:  # noqa: BLE001 - an unparsable demo is a client-visible data problem
        store.log_note("demo", f"{demo_id} parse failed: {type(exc).__name__}: {exc}; "
                       f"{traceback.format_exc()!r}")
        raise HTTPException(status_code=422, detail="Demo file could not be parsed") from exc


def _revision(request: Request, demo_id: str) -> tuple:
    """Which file the demo ID points at now. Read before loading: a file replaced in
    between is then cached under the old revision and rebuilt on the next request."""
    try:
        return request.app.state.demo_cache.revision(demo_id)
    except (KeyError, OSError):
        return ()  # _load_demo answers with the matching HTTP error


@router.get("/{demo_id}/movement-map")
async def match_movement_map(
    demo_id: str, request: Request, player: str,
    spec: MatchFilterSpec = Depends(_match_filter),
):
    from server.viewmodels.movement_map import movement_map

    revision = _revision(request, demo_id)
    demo = await _load_demo(request, demo_id)
    if player not in set(map(str, demo.players.get("sid", []))):
        raise HTTPException(status_code=404, detail="Player not found")
    key = (demo_id, revision, player, spec.side, spec.round_from, spec.round_to)
    return await asyncio.to_thread(_movement_cache.get_or_create, key, lambda: movement_map(demo, player, spec))


@router.get("/{demo_id}/bundle")
async def match_bundle(
    demo_id: str,
    request: Request,
    spec: MatchFilterSpec = Depends(_match_filter),
    player: str | None = None,
    lang: str = "en",
):
    revision = _revision(request, demo_id)
    demo = await _load_demo(request, demo_id)
    bundle = build_match_bundle(
        demo, demo_id=demo_id, revision=revision, player=player, spec=spec, lang=lang,
    )
    from server.services.faceit import match_info

    roster = bundle.get("roster") or []
    faceit = await asyncio.to_thread(
        match_info, demo_id, [str(person["sid"]) for person in roster],
        (getattr(demo, "header", None) or {}).get("server_name"),
        {str(person["sid"]): person["team"] for person in roster},
    )
    if faceit is not None:
        bundle["faceit"] = faceit
    return bundle


@router.get("/{demo_id}/replay/{round_no}")
async def match_replay_round(
    demo_id: str,
    round_no: int,
    request: Request,
):
    demo = await _load_demo(request, demo_id)
    windows = demo.round_windows or {}
    if round_no not in windows:
        raise HTTPException(status_code=404, detail="Round not found")
    try:
        data = core.round_replay_data(demo, round_no)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Replay data is unavailable for this round") from exc
    duels = core.round_duels(
        core.build_duels(demo, 3.0), windows[round_no], demo.tickrate,
    )
    outcomes = core.round_outcomes(demo)
    return _clean({
        "round": round_no,
        "data": data,
        "duels": duels,
        "outcome": outcomes.get(round_no, {}),
        "map": demo.header.get("map_name"),
    })


@router.get("/{demo_id}/replay/{round_no}/payload")
async def match_replay_payload(
    demo_id: str,
    round_no: int,
    request: Request,
    lang: str = "en",
    tick: int | None = None,
    victim: str | None = None,
):
    from server.viewmodels.replay import build_replay_payload

    demo = await _load_demo(request, demo_id)
    try:
        return build_replay_payload(
            demo, round_no, lang=lang, selected_tick=tick, selected_victim=victim,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Replay data is unavailable for this round") from exc
