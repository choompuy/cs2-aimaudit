"""The Dashboard's tab data on top of core.aggregate: pure pandas, no web framework.

Every function takes the View of core.aggregate (or its pieces) and returns plain
dicts / frames."""

from .benchmarks import (
    bench_of,
    normalise,
)
from .coaching import (
    insights2,
)
from .composites import (
    radar_profile,
    scores,
)
from .grenades import (
    utility_blocks,
)
from .losses import (
    _causes,
    cause_of,
    classified_share,
    cond_winrates,
    loss_causes,
    who_first,
)
from .shooting import (
    hitgroups,
    speed_accuracy,
    sprays,
    weapon_ladder,
)
from .tabs import (
    build_tab_data,
)
from .teamplay import (
    event_timing,
    isolation,
    kast_split,
    role_of,
    trade_funnel,
)

__all__ = [
    "_causes",
    "bench_of",
    "build_tab_data",
    "cause_of",
    "classified_share",
    "cond_winrates",
    "event_timing",
    "hitgroups",
    "insights2",
    "isolation",
    "kast_split",
    "loss_causes",
    "normalise",
    "radar_profile",
    "role_of",
    "scores",
    "speed_accuracy",
    "sprays",
    "trade_funnel",
    "utility_blocks",
    "weapon_ladder",
    "who_first",
]
