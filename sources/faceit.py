"""FACEIT match history and demo downloads via the official Data API v4.

The player's SteamID64 resolves to a FACEIT player_id either through
FACEIT_NICKNAME (verified against the profile's steam_id_64) or through the
roster of FACEIT demos already in the library. Match history gives scores and
the finish time; the played map comes from the match stats endpoint; the demo
file URL is resolved lazily at download time.
"""

from __future__ import annotations

import contextlib
import os
import re
import urllib.parse
from dataclasses import replace
from datetime import UTC, datetime

import store
from sources.model import (
    AuthError,
    DemoState,
    MatchRecord,
    ProviderError,
    RateLimitError,
)

# FACEIT match ids look like "1-bb13fd78-e183-4d37-8a4b-ceed67da5265"; the same
# regex as server/services/faceit.py keeps the "N-" prefix.
_MATCH_ID = re.compile(
    r"(?<![0-9a-z])((?:\d+-)?[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?![0-9a-f])",
    re.IGNORECASE,
)

_API = "https://open.faceit.com/data/v4"
_DOWNLOADS = "https://open.faceit.com/download/v2"
_GAME = "cs2"
# history entries that new get a stats call for the played map
_DETAIL_LIMIT = 10
# library FACEIT entries scanned when resolving the player by roster
_ROSTER_SCAN = 15

_player_cache: dict[str, str | None] = {}


def api_key() -> str:
    """The FACEIT API key saved in Settings (accounts.json)."""
    try:
        return str(store.read_accounts().get("faceit_api_key") or "").strip()
    except Exception:  # noqa: BLE001 - an unreadable accounts file means no key
        return ""


def _int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class FaceitProvider:
    """FACEIT Data API v4: history listing and demo download."""

    def __init__(self, cfg=None, transport=None):
        self.transport = transport

    # ------------------------------------------------------------- plumbing
    def _transport(self, transport=None):
        if transport is not None:
            return transport
        if self.transport is not None:
            return self.transport
        from sources.http import HttpTransport

        return HttpTransport()

    def _headers(self) -> dict:
        key = api_key()
        if not key:
            raise ProviderError("FACEIT API key is not set", key="src_err_faceit_key")
        return {"Authorization": f"Bearer {key}", "Accept": "application/json"}

    def _get(self, path: str, transport=None) -> dict:
        return self._transport(transport).get_json(
            f"{_API}{path}", headers=self._headers()
        )

    # ------------------------------------------------------- player resolve
    def player_id(self, steam_id64: str, transport=None) -> str | None:
        """FACEIT player_id for a SteamID64 (cached for the process)."""
        key = str(steam_id64)
        if key in _player_cache:
            return _player_cache[key]
        pid = self._by_nickname(key, transport) or self._by_roster(key, transport)
        _player_cache[key] = pid
        return pid

    def _by_nickname(self, steam_id64: str, transport=None) -> str | None:
        nickname = (
            os.environ.get("FACEIT_NICKNAME")
            or str(store.read_accounts().get("faceit_nickname") or "").strip()
        )
        if not nickname:
            return None
        query = urllib.parse.urlencode(
            {"nickname": nickname, "game": _GAME, "limit": 5}
        )
        try:
            data = self._get(f"/search/players?{query}", transport)
        except ProviderError:
            return None
        for item in data.get("items") or []:
            pid = str(item.get("player_id") or "")
            if not pid:
                continue
            try:
                profile = self._get(f"/players/{pid}", transport)
            except ProviderError:
                continue
            if str(profile.get("steam_id_64") or "") == steam_id64:
                return pid
        return None

    def _match_id_of(self, entry: dict) -> str | None:
        """The FACEIT match id of a library demo: the importer's binding, or the
        UUID FACEIT keeps in the demo filename."""
        meta = entry.get("match") or {}
        if meta.get("provider") == "faceit" and meta.get("match_id"):
            return str(meta["match_id"])
        for value in (entry.get("orig"), entry.get("file"), entry.get("name")):
            if value:
                found = _MATCH_ID.search(str(value))
                if found:
                    return found.group(1)
        return None

    def _by_roster(self, steam_id64: str, transport=None) -> str | None:
        """The FACEIT player_id sits next to the SteamID64 in any FACEIT match
        roster — the demos already in the library are enough."""
        scanned = 0
        for entry in store.list_demos():
            match_id = self._match_id_of(entry)
            if not match_id:
                continue
            scanned += 1
            if scanned > _ROSTER_SCAN:
                break
            try:
                data = self._get(f"/matches/{match_id}", transport)
            except (AuthError, RateLimitError):
                raise
            except ProviderError:
                continue
            teams = data.get("teams")
            if isinstance(teams, dict):
                teams = list(teams.values())
            for team in teams or []:
                for slot in (team.get("roster") or []):
                    if str(slot.get("game_player_id") or "") == steam_id64:
                        pid = str(slot.get("player_id") or "")
                        if pid:
                            return pid
        return None

    # ------------------------------------------------------------- history
    def list_matches(self, n: int | None = None, *, transport=None) -> list[MatchRecord]:
        from sources.accounts import active_steam_id64

        accounts = store.read_accounts()
        steam_id64 = (
            str(accounts.get("active_account") or "")
            or str(accounts.get("steam_id64") or "")
            or active_steam_id64()
        )
        if not steam_id64:
            raise ProviderError("no Steam account configured", key="src_err_faceit_player")
        pid = self.player_id(steam_id64, transport)
        if not pid:
            raise ProviderError(
                "FACEIT player not found for this Steam account", key="src_err_faceit_player"
            )
        # the profile names the SteamID64 bound to this FACEIT player: persist it
        # so cached matches can be attributed to an account even before they
        # carry per-record tags
        faceit_sid = self._steam_id_of(pid, steam_id64, transport)
        self._remember_faceit_account(faceit_sid)
        limit = min(max(int(n or 30), 1), 100)
        data = self._get(
            f"/players/{pid}/history?game={_GAME}&limit={limit}", transport
        )
        records: list[MatchRecord] = []
        for index, item in enumerate(data.get("items") or []):
            rec = self._record(item, pid)
            if rec is None:
                continue
            if index < _DETAIL_LIMIT and rec.demo == DemoState.READY:
                try:
                    rec = replace(rec, map_name=self._map_name(rec.match_id, transport) or rec.map_name)
                except ProviderError:
                    pass
            records.append(rec)
        self._probe_download(records, transport)
        # the history belongs to the Steam account bound to the FACEIT player —
        # tag every record so the library can filter by account
        records = [
            replace(rec, extra={**rec.extra, "account": faceit_sid}) for rec in records
        ]
        return records

    def _steam_id_of(self, pid: str, fallback: str, transport=None) -> str:
        """The SteamID64 bound to this FACEIT player (profile.steam_id_64)."""
        try:
            profile = self._get(f"/players/{pid}", transport)
        except ProviderError:
            return fallback
        return str(profile.get("steam_id_64") or "") or fallback

    @staticmethod
    def _remember_faceit_account(steam_id64: str) -> None:
        """Persist which Steam account the FACEIT history belongs to."""
        try:
            accounts = store.read_accounts()
            if accounts.get("faceit_steam_id64") != steam_id64:
                accounts["faceit_steam_id64"] = steam_id64
                store.write_accounts(accounts)
        except Exception:  # noqa: BLE001 - attribution is best-effort
            pass

    def _demo_resource(self, match_id: str, transport=None) -> str:
        """The match's private demo URL (demo_url in the match detail)."""
        data = self._get(f"/matches/{match_id}", transport)
        urls = data.get("demo_url") or []
        url = str(urls[0]) if urls else ""
        return url if url.startswith("https://") else ""

    def _signed_url(self, resource_url: str, transport=None) -> str:
        """Exchange the private resource URL for a signed download URL. Needs a
        token with the Downloads API scope — a plain developer key gets 403."""
        data = self._transport(transport).post_json(
            f"{_DOWNLOADS}/demos/download",
            {"resource_url": resource_url},
            headers=self._headers(),
        )
        url = str((data.get("payload") or {}).get("download_url") or "")
        if not url.startswith("https://"):
            raise ProviderError("FACEIT returned no signed demo URL", key="src_err_faceit_download")
        return url

    def _probe_download(self, records: list[MatchRecord], transport=None) -> None:
        """One exchange per refresh: without the Downloads API scope every demo
        button would fail the same way, so the rows stop offering it (UNKNOWN).
        A transient failure leaves the records READY — the click retries."""
        for rec in records:
            if rec.demo != DemoState.READY:
                continue
            try:
                resource = self._demo_resource(rec.match_id, transport)
                if not resource:
                    continue
                self._signed_url(resource, transport)
            except AuthError as exc:
                records[:] = [
                    replace(item, demo=DemoState.UNKNOWN)
                    if item.demo == DemoState.READY
                    else item
                    for item in records
                ]
                store.log_note("faceit", f"demo download scope missing: {exc}")
                return
            except ProviderError:
                return
            return

    def _record(self, item: dict, pid: str) -> MatchRecord | None:
        match_id = str(item.get("match_id") or "")
        if not match_id or item.get("status") != "finished":
            return None
        played = item.get("finished_at") or item.get("started_at")
        played_at = (
            datetime.fromtimestamp(int(played), tz=UTC)
            if _int(played) is not None
            else None
        )
        teams = item.get("teams") or {}
        my_key = None
        level = None
        for key, team in teams.items():
            if not isinstance(team, dict):
                continue
            for player in team.get("players") or []:
                if str(player.get("player_id") or "") == pid:
                    my_key = key
                    level = _int(player.get("skill_level"))
        results = item.get("results") or {}
        raw_score = results.get("score") or {}
        other_key = "faction2" if my_key == "faction1" else "faction1"
        mine, theirs = _int(raw_score.get(my_key)), _int(raw_score.get(other_key))
        score = (mine, theirs) if mine is not None and theirs is not None else None
        winner = results.get("winner")
        result = (
            "win" if winner == my_key else "loss"
        ) if winner and my_key else None
        if winner == "tie":
            result = "tie"
        return MatchRecord(
            provider="faceit",
            match_id=match_id,
            played_at=played_at,
            map_name=None,
            mode="FACEIT",
            score=score,
            result=result,
            demo=DemoState.READY,
            demo_ref=None,  # resolved from the match detail at download time
            # the room URL template FACEIT itself returns (faceit_url); {lang}
            # is filled by the page with the UI language
            page_url=f"https://www.faceit.com/{{lang}}/cs2/room/{match_id}",
            extra={
                "game_mode": item.get("game_mode"),
                "competition": item.get("competition_name"),
                # match-time skill level from the history roster: the rank a
                # not-yet-downloaded FACEIT row can already show
                "level": level,
            },
        )

    def _map_name(self, match_id: str, transport=None) -> str | None:
        """The played map lives in the match stats, not the match detail."""
        data = self._get(f"/matches/{match_id}/stats", transport)
        for round_ in data.get("rounds") or []:
            stats = round_.get("round_stats") or {}
            map_name = stats.get("Map")
            if map_name:
                return str(map_name)
        return None

    # ------------------------------------------------------------ download
    def fetch_demo(self, rec: MatchRecord, *, progress=None, cancel=None, folder=None, transport=None) -> dict:
        """Download the match's .dem.zst into the library; returns its entry."""
        resource = self._demo_resource(rec.match_id, transport)
        if not resource:
            raise ProviderError("FACEIT has no demo for this match", key="src_err_no_demo")
        try:
            url = self._signed_url(resource, transport)
        except AuthError as exc:
            raise ProviderError(str(exc), key="src_err_faceit_download_scope") from exc
        name = urllib.parse.urlsplit(resource).path.rsplit("/", 1)[-1] or f"{rec.match_id}.dem.zst"
        dest = os.path.join(
            store.demos_dir(), f".incoming-{os.urandom(4).hex()}.faceit"
        )
        try:
            self._transport(transport).download(
                url, dest, progress=progress, cancel=cancel
            )
            return store.add_demo(dest, name)
        finally:
            with contextlib.suppress(OSError):
                os.remove(dest)
