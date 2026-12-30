"""Stable API contracts shared by the local web client and backend."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class APIError(BaseModel):
    code: str
    message: str


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str


class VersionResponse(BaseModel):
    version: str
    api_version: str = "1"


class FilterSpec(BaseModel):
    """Normalized Dashboard filters; absent values mean no restriction."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    player: str | None = None
    period: Literal["7d", "30d", "90d", "all", "dates", "last_n"] = "all"
    date_from: date | None = None
    date_to: date | None = None
    last_n: int | None = Field(default=None, ge=1, le=10000)
    side: Literal["All", "CT", "T"] = "All"
    maps: tuple[str, ...] = ()
    # match modes (core.matchlist KINDS); empty = every 5v5 mode, Wingman only when asked
    kinds: tuple[str, ...] = ()
    weapons: tuple[str, ...] = ()
    classes: tuple[str, ...] = ()
    duel_type: Literal["all", "opening", "trades", "other"] = "all"
    distance_min: float | None = Field(default=None, ge=0)
    distance_max: float | None = Field(default=None, ge=0)
    exclude_multi_target: bool = True

    @model_validator(mode="after")
    def validate_ranges(self) -> FilterSpec:
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must not be after date_to")
        if self.period == "last_n" and self.last_n is None:
            raise ValueError("last_n is required for period=last_n")
        if (
            self.distance_min is not None
            and self.distance_max is not None
            and self.distance_min > self.distance_max
        ):
            raise ValueError("distance_min must not exceed distance_max")
        return self

    def core_filters(self):
        """Adapt the shared UI filter contract to core's existing shot/duel filter."""
        from core.filters import Filters

        return Filters(
            weapons=set(self.weapons) or None,
            classes=set(self.classes) or None,
            side=None if self.side == "All" else self.side,
            dist=(
                self.distance_min if self.distance_min is not None else 0.0,
                self.distance_max if self.distance_max is not None else float("inf"),
            ) if self.distance_min is not None or self.distance_max is not None else None,
        )


class MatchFilterSpec(BaseModel):
    """Match-page filters; round bounds are inclusive and 1-based."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    side: Literal["All", "CT", "T"] = "All"
    round_from: int | None = Field(default=None, ge=1)
    round_to: int | None = Field(default=None, ge=1)
    weapons: tuple[str, ...] = ()
    classes: tuple[str, ...] = ()
    results: tuple[Literal["kill", "death"], ...] = ()
    distance_min: float | None = Field(default=None, ge=0)
    distance_max: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_ranges(self) -> MatchFilterSpec:
        if (self.round_from is None) != (self.round_to is None):
            raise ValueError("round_from and round_to must be supplied together")
        if self.round_from is not None and self.round_from > self.round_to:
            raise ValueError("round_from must not exceed round_to")
        if (
            self.distance_min is not None
            and self.distance_max is not None
            and self.distance_min > self.distance_max
        ):
            raise ValueError("distance_min must not exceed distance_max")
        return self


class LibraryMatch(BaseModel):
    key: str
    demo_id: str | None = None
    provider: str | None = None
    match_id: str | None = None
    map: str | None = None
    mode: str | None = None
    kind: str = "manual"
    played_at: str | None = None
    score: tuple[int, int] | None = None
    result: str | None = None
    demo_state: str
    missing: bool = False
    has_stats: bool = False
    line: dict | None = None
    rank: dict | None = None
    faceit: dict | None = None
    page_url: str | None = None
    account: str | None = None


class LibraryResponse(BaseModel):
    matches: list[LibraryMatch]
    count: int
    signature: str
    benchmarks: dict | None = None
    rank_images: dict[int, str] = Field(default_factory=dict)
    faceit_icons: dict[int, str] = Field(default_factory=dict)
    ranks_pending: bool = False


class DownloadTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["replays", "library", "custom"] = "replays"
    dir: str = Field(default="", max_length=2048)


class SettingsAccounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    steam_id64: str = Field(default="", max_length=17, pattern=r"^(?:|\d{17})$")
    replays_dir: str = Field(default="", max_length=2048)
    downloads: dict[str, DownloadTarget] | None = None
    faceit_api_key: str | None = Field(default=None, max_length=256, pattern=r"^[A-Za-z0-9_-]*$")
    faceit_limit: Literal[30, 60, 90] | None = None
