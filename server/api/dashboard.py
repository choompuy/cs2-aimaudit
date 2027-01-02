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


@router.get("/ranks")
def dashboard_ranks(request: Request, spec: FilterSpec = Depends(_filter_spec)):
    """Rank history for the selected player and the same matches as the dashboard."""
    import store
    import core.matchstats as matchstats
    from datetime import datetime, UTC
    from server.services import library_ranks
    from server.viewmodels.tables import _rank_images

    # ranks have their own window: the last N of each ladder, not of all matches together
    per_ladder = spec.last_n if getattr(spec, "period", None) == "last_n" else None
    bundle = build_dashboard_bundle(spec.model_copy(update={"period": "all", "last_n": None}) if per_ladder else spec)
    player = bundle.get("player")
    matches = bundle.get("matches") or []
    ids = {row.get("demo_id") for row in matches}
    library = store.list_demos()
    entries = {entry["id"]: entry for entry in library if entry["id"] in ids}
    pending = library_ranks.schedule(request.app.state.jobs, list(entries.values())) if player else False
    rows = []
    seeds = {}
    faceit_levels: set[int] = set()
    # every rank observation in the window (demo or provider-cache row); matches
    # without a rank update resolve to a carried/first-known/zero value afterwards
    obs_list: list[dict] = []

    def timestamp(value):
        try:
            parsed = datetime.fromisoformat(value)
            return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
        except (TypeError, ValueError):
            return None

    # Seed the last known rank from matches before the selected period.
    start = timestamp(matches[0].get("played_at")) if matches else None
    history = []
    if player and start:
        for entry in library:
            if entry["id"] in ids:
                continue
            meta = entry.get("match") or {}
            from core.matchlist import kind_of
            faceit_entry = kind_of(meta.get("provider"), meta.get("mode")) == "faceit"
            rank = None if faceit_entry else (library_ranks.read_ranks(entry) or {}).get(str(player))
            level = (
                (library_ranks.read_faceit(entry).get("levels") or {}).get(str(player))
                if faceit_entry
                else None
            )
            if faceit_entry and not level:
                continue
            if not faceit_entry and (not rank or rank.get("type") not in (11, 12) or not rank.get("new")):
                continue
            stats = matchstats.read_cached(store.demo_path(entry)) or {}
            when = timestamp(stats.get("played_at"))
            if not when or when >= start:
                continue
            if faceit_entry:
                history.append((when, ("faceit", None), int(level)))
                continue
            kind = "premier" if rank["type"] == 11 else "competitive"
            group = (kind, stats.get("map") if kind == "competitive" else None)
            history.append((when, group, rank["new"]))
        for _, group, value in sorted(history, key=lambda row: row[0]):
            seeds[group] = value
    for match in matches:
        entry = entries.get(match.get("demo_id"))
        if not entry or not player:
            continue
        # FACEIT demos have no Valve rank events; the rank caches store the
        # players' match-time FACEIT level (and current ELO as a secondary
        # number), which the trend draws as its own mode.
        faceit_data = library_ranks.read_faceit(entry)
        if faceit_data:
            level = (faceit_data.get("levels") or {}).get(str(player))
            obs_list.append({
                "demo_id": match["demo_id"], "map": match.get("map"), "date": match.get("played_at"),
                "kind": "faceit", "group": ("faceit", None), "type": 0,
                "value": int(level) if level else None,
                "elo": (faceit_data.get("elo") or {}).get(str(player)),
                "result": match.get("result") or "", "score": match.get("score"),
            })
            continue
        cached = library_ranks.read_ranks(entry)
        if cached is None or match.get("kind") == "faceit":
            continue
        rank = cached.get(str(player))
        if rank and (rank.get("type") not in (11, 12) or not rank.get("new")):
            rank = None
        observed_types = {r.get("type") for r in cached.values() if r.get("type") in (11, 12)}
        parsed_mode = library_ranks.read_mode(entry)
        kind = ("premier" if rank["type"] == 11 else "competitive") if rank else (
            "premier" if parsed_mode == "Premier" or observed_types == {11} else
            "competitive" if parsed_mode == "Competitive" or observed_types == {12} else
            match.get("kind")
        )
        if kind not in ("premier", "competitive"):
            continue
        group = (kind, match.get("map") if kind == "competitive" else None)
        obs_list.append({
            "demo_id": match["demo_id"], "map": match.get("map"), "date": match.get("played_at"),
            "kind": kind, "group": group, "type": 11 if kind == "premier" else 12,
            "value": int(rank["new"]) if rank and rank.get("new") else None,
            "elo": None, "result": match.get("result") or "",
            "score": match.get("score"),
        })
    # FACEIT matches without a downloaded demo still carry the match-time level
    # in the provider cache; they join the same trend under the same filters.
    if player and spec is not None and (not spec.kinds or "faceit" in spec.kinds):
        import sources
        from server.viewmodels.dashboard import _period

        _, date_from, date_to = _period(spec)
        faceit_sid = str(store.read_accounts().get("faceit_steam_id64") or "")
        downloaded = {
            str((entry.get("match") or {}).get("match_id") or "")
            for entry in library
            if (entry.get("match") or {}).get("provider") == "faceit"
        }
        for rec in sources.read_cache("faceit"):
            if str(rec.match_id) in downloaded:
                continue
            if str((rec.extra or {}).get("account") or faceit_sid) != player:
                continue
            try:
                level = int((rec.extra or {}).get("level"))
            except (TypeError, ValueError):
                level = None
            when = rec.played_at
            if when is None:
                continue
            day = when.date()
            if (date_from and (day is None or day < date_from)) or (
                date_to and (day is None or day > date_to)
            ):
                continue
            if spec.maps and rec.map_name not in spec.maps:
                continue
            obs_list.append({
                "demo_id": None, "map": rec.map_name, "date": when.isoformat(),
                "kind": "faceit", "group": ("faceit", None), "type": 0,
                "value": level, "elo": None, "result": rec.result or "",
                "score": list(rec.score) if rec.score else None,
                "page_url": rec.page_url,
            })
    # Resolve every observation per ladder: a real rank update wins; matches
    # without one take the carried last-known value, then the first known rank
    # of the window (backfill), and 0 when the player has no rank at all.
    # Filled rows are inferred, so the chart draws them dotted.
    by_group: dict[tuple, list[dict]] = {}
    for item in obs_list:
        by_group.setdefault(item["group"], []).append(item)
    for group, items in by_group.items():
        kind = group[0]
        items.sort(key=lambda item: item["date"] or "")
        carry = seeds.get(group)
        first = next((item["value"] for item in items if item["value"]), None)
        for item in items:
            if item["value"]:
                carry = item["value"]
                shown, inferred = item["value"], False
            elif carry is not None:
                shown, inferred = carry, True
            elif first is not None:
                shown, inferred = first, True
            else:
                shown, inferred = 0, True
            if kind == "faceit":
                faceit_levels.add(shown)
            rows.append({
                "demo_id": item["demo_id"], "map": item["map"], "date": item["date"],
                "kind": kind, "type": item["type"], "value": shown,
                "level": shown if kind == "faceit" else None, "elo": item["elo"],
                "inferred": inferred, "result": item["result"], "score": item["score"],
                "page_url": item.get("page_url"),
            })
    rows.sort(key=lambda row: row.get("date") or "")
    if per_ladder:
        taken: dict[tuple, int] = {}
        newest = []
        for row in reversed(rows):
            ladder = (row["kind"], row["map"] if row["kind"] == "competitive" else None)
            taken[ladder] = taken.get(ladder, 0) + 1
            if taken[ladder] <= per_ladder:
                newest.append(row)
        rows = newest[::-1]
    images = _rank_images({str(i): {"type": 12, "new": i} for i in range(1, 19)})
    from server.services.faceit import rank_icons

    return {
        "rows": rows,
        "pending": pending,
        "rank_images": images,
        "faceit_icons": rank_icons(faceit_levels),
    }


@router.get("/maps/images")
def dashboard_map_images(maps: str = Query(default="", max_length=6000), icons_only: bool = False):
    from server.services.map_images import map_images

    return map_images(maps.split(","), icons_only=icons_only)


@router.get("/maps/positions")
def dashboard_map_positions(
    map_name: str = Query(..., alias="map", min_length=1, max_length=200),
    spec: FilterSpec = Depends(_filter_spec),
    lang: str = "en",
):
    """Every duel of one map over the map-cards window, as radar points."""
    from server.viewmodels.dashboard import build_map_positions

    return build_map_positions(spec, map_name, lang=lang)


def _icon_uris(keys: dict[str, str | None]) -> dict[str, str]:
    """Data URIs by the name the page uses, for the icons that are installed."""
    from ui import icons

    return {name: icon["uri"] for name, key in keys.items() if key and (icon := icons.icon(key))}


def _weapon_icons(rows) -> dict[str, str]:
    """The icons of the by-weapon rows."""
    from ui import icons

    names = [str(row.get("weapon")) for row in rows or [] if isinstance(row, dict)]
    return _icon_uris({name: icons.weapon_key(name) for name in names})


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
    bundle = {**bundle, "weapon_icons": _weapon_icons(bundle.get("by_weapon")), "icons": _icon_uris({"burning": "burning"})}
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
