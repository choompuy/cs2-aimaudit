"""Filter contract endpoint used to validate URL/query serialization."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from server.schemas import FilterSpec

router = APIRouter(prefix="/api")


def _filter_spec(
    player: str | None = None,
    period: Literal["7d", "30d", "90d", "all", "dates", "last_n"] = "all",
    date_from: date | None = None,
    date_to: date | None = None,
    last_n: int | None = Query(default=None, ge=1, le=10000),
    side: Literal["All", "CT", "T"] = "All",
    maps: Annotated[list[str] | None, Query()] = None,
    weapons: Annotated[list[str] | None, Query()] = None,
    classes: Annotated[list[str] | None, Query()] = None,
    duel_type: Literal["all", "opening", "trades", "other"] = "all",
    distance_min: float | None = Query(default=None, ge=0),
    distance_max: float | None = Query(default=None, ge=0),
    exclude_multi_target: bool = True,
) -> FilterSpec:
    return FilterSpec(
        player=player, period=period, date_from=date_from, date_to=date_to,
        last_n=last_n, side=side, maps=tuple(maps or ()),
        weapons=tuple(weapons or ()), classes=tuple(classes or ()),
        duel_type=duel_type, distance_min=distance_min,
        distance_max=distance_max, exclude_multi_target=exclude_multi_target,
    )


@router.get("/filters")
def filters(spec: FilterSpec = Depends(_filter_spec)):
    return spec.model_dump(mode="json")
