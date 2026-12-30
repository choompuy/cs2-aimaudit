"""The unified match list: provider records, library entries and cached summaries merged
into one row per match.

Merge key: (provider, match_id) when known, else the library id. Sorted by match time
(provider, summary, file mtime); undated rows last. Never parses demos."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, UTC

from sources.model import DEMO_KEEP_DAYS, DemoState, MatchRecord

__all__ = ["KINDS", "MatchRow", "build_rows", "kind_of", "manual_demo_ready"]

# the Source column's two values today (a provider id or your own file)
SOURCE_FILE = "file"

# official modes by name, FACEIT by provider, otherwise Other until a demo identifies the mode
KINDS = ("competitive", "premier", "wingman", "faceit", "other", "manual")


def kind_of(provider: str | None, mode: str | None) -> str:
    """The pool a match belongs to (one of KINDS)."""
    m = str(mode or "").lower()
    if "faceit" in m or provider == "faceit":
        return "faceit"
    if "premier" in m:
        return "premier"
    if "wingman" in m:
        return "wingman"
    if "competitive" in m:
        return "competitive"
    if provider == "steam":
        return "other"
    if provider:
        return "competitive"
    return "manual"


@dataclass
class MatchRow:
    """One row of the Matches table: everything the actions need."""

    key: str  # unique: "<provider>:<match_id>" | "lib:<demo_id>"
    demo_id: str | None  # library entry id when the demo is in the library
    provider: str | None  # "steam" | None (your own demo file)
    match_id: str | None
    rec: MatchRecord | None  # the cached provider record, when one exists
    entry: dict | None  # the library entry, when the demo is in it
    map_name: str | None
    mode: str | None
    played_at: datetime | None
    score: tuple[int, int] | None  # (mine, theirs), when known
    result: str | None  # "win" | "loss" | "tie" | None
    demo_state: str  # a DemoState value; DOWNLOADED once the demo is in
    missing: bool  # a linked demo whose file is gone (locate it again)
    stats: dict | None  # the cached per-match summary, when computed
    page_url: str | None = None  # the match's page on the provider's site

    @property
    def source(self) -> str:
        """The Source badge: the provider id, or "file" for your own demo."""
        return self.provider or SOURCE_FILE

    @property
    def kind(self) -> str:
        """The pool this match belongs to (one of KINDS)."""
        return kind_of(self.provider, self.mode)


def _iso(v) -> datetime | None:
    if isinstance(v, datetime):
        return v
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v)
        except ValueError:
            return None
    return None


def _entry_time(entry: dict) -> datetime | None:
    """A library entry's stand-in for the match time: the linked file's
    mtime when known (the entry records it), else when it was added."""
    mt = entry.get("mtime_ns")
    if isinstance(mt, int) and mt > 0:
        return datetime.fromtimestamp(mt / 1e9, tz=UTC)
    return _iso(entry.get("added"))


def _entry_match(entry: dict) -> dict:
    m = entry.get("match")
    return m if isinstance(m, dict) else {}


def _score(v) -> tuple[int, int] | None:
    if isinstance(v, (list, tuple)) and len(v) == 2:
        try:
            a, b = int(v[0]), int(v[1])
        except (TypeError, ValueError):
            return None
        return (a, b)
    return None


def _stats_of(stats_of, entry: dict | None):
    """The cached summary of a library entry; a broken cache reads as none."""
    if entry is None or stats_of is None:
        return None
    try:
        return stats_of(entry)
    except Exception:  # noqa: BLE001 - a broken cache file is no reason to die
        return None


def _aged(rec: MatchRecord) -> str:
    """The record's demo state today: a list kept from an earlier refresh says "ready"
    for a game whose demo Valve has deleted since (DEMO_KEEP_DAYS). FACEIT keeps
    its demos on its own CDN, so the Valve retention window does not apply."""
    if rec.demo == DemoState.READY and rec.provider == "steam" and rec.played_at is not None:
        w = rec.played_at if rec.played_at.tzinfo else rec.played_at.replace(tzinfo=UTC)
        if datetime.now(UTC) - w > timedelta(days=DEMO_KEEP_DAYS):
            return DemoState.EXPIRED
    return rec.demo


def _record_row(rec: MatchRecord, entry: dict | None, stats) -> MatchRow:
    """A row for a provider record, merged with its library entry (if downloaded)."""
    em = _entry_match(entry or {})
    en = entry or {}
    st = stats or {}
    return MatchRow(
        key=f"{rec.provider}:{rec.match_id}",
        demo_id=entry["id"] if entry is not None else None,
        provider=rec.provider,
        match_id=rec.match_id,
        rec=rec,
        entry=entry,
        map_name=rec.map_name or en.get("map") or st.get("map"),
        mode=rec.mode or em.get("mode"),
        played_at=rec.played_at
        or _iso(st.get("played_at"))
        or (_entry_time(entry) if entry is not None else None),
        score=rec.score or _score(st.get("score")) or _score(em.get("score")),
        result=rec.result or st.get("result") or em.get("result"),
        demo_state=(
            # deleted in CS2 and still on Valve's servers: offer the download again
            DemoState.DOWNLOADED
            if entry is not None and not (entry.get("status") == "missing" and _aged(rec) == DemoState.READY)
            else _aged(rec)
        ),
        missing=bool(entry is not None and entry.get("status") == "missing"),
        stats=stats,
        page_url=rec.page_url or em.get("page_url"),
    )


def _library_row(e: dict, stats) -> MatchRow:
    """A row for a library entry no cached record claims."""
    m = _entry_match(e)
    st = stats or {}
    provider = str(m.get("provider")) if m.get("provider") else None
    mid = str(m.get("match_id")) if m.get("match_id") else None
    return MatchRow(
        key=f"{provider}:{mid}" if provider and mid else f"lib:{e['id']}",
        demo_id=e["id"],
        provider=provider,
        match_id=mid,
        rec=None,
        entry=e,
        map_name=e.get("map") or st.get("map"),
        mode=m.get("mode"),
        played_at=_iso(m.get("played_at")) or _iso(st.get("played_at")) or _entry_time(e),
        score=_score(m.get("score")) or _score(st.get("score")),
        result=m.get("result") or st.get("result"),
        demo_state=DemoState.DOWNLOADED,
        missing=bool(e.get("status") == "missing"),
        stats=stats,
        page_url=m.get("page_url"),
    )


def build_rows(
    records: list[MatchRecord],
    lib: list[dict],
    stats_of=None,
) -> list[MatchRow]:
    """Merge the provider caches and the library into rows, newest first. `stats_of(entry)`
    supplies the cached summary or None."""
    # the library's provider-bound entries, by (provider, match_id)
    by_match: dict[tuple[str, str], dict] = {}
    for e in lib:
        m = _entry_match(e)
        p, mid = m.get("provider"), m.get("match_id")
        if p and mid:
            by_match[(str(p), str(mid))] = e

    rows: list[MatchRow] = []
    claimed: set[str] = set()  # library entry ids already merged into a row

    # 1) every cached provider record, merged with its library entry
    for rec in records:
        entry = by_match.get((rec.provider, rec.match_id))
        if entry is not None:
            claimed.add(entry["id"])
        rows.append(_record_row(rec, entry, _stats_of(stats_of, entry)))

    # 2) the library entries no cached record claims
    for e in lib:
        if e["id"] in claimed:
            continue
        rows.append(_library_row(e, _stats_of(stats_of, e)))

    rows.sort(
        key=lambda r: r.played_at or datetime.min.replace(tzinfo=UTC),
        reverse=True,
    )
    return rows


def manual_demo_ready(rec: MatchRecord) -> bool:
    """A "manual" record whose demo file really sits on disk (importable)."""
    return (
        rec.demo == DemoState.MANUAL
        and bool(rec.demo_ref)
        and os.path.isfile(str(rec.demo_ref))
    )
