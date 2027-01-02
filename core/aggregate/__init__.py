"""Cross-match aggregates for the Dashboard page: pure pandas over the cached
per-match summaries (core/matchstats), never a demo parse, no web framework.

build_frames() reads the library once, apply_view() narrows it to the filters and
the other functions read the resulting View. Column names stay language-neutral
(metric ids); METRICS is the one place that knows each metric's unit, format and
which direction is better."""

from core.matchstats import STATS_VERSION

from .breakdowns import (
    by_band,
    by_duel_type,
    by_map,
    by_weapon,
    distribution,
)
from .frames import (
    Frames,
    build_frames,
)
from .metrics import (
    DELTA_MAX,
    _sum,
    delta_block,
    delta_windows,
    metric_value,
    rating_rows,
    summarize,
)
from .registry import (
    BANDS,
    CS_SPEED,
    ERR_BAD_DEG,
    ERR_BINS,
    ISO_ZONE,
    METRICS,
    MIN_N_DUELS,
    PLACE_MIN_N,
    MIN_N_MATCHES,
    MIN_WINDOW_MATCHES,
)
from .rounds import (
    clutches,
    form,
    multikills,
    records,
)
from .trends import (
    trend,
)
from .verdicts import (
    insights,
)
from .view import (
    View,
    apply_view,
    newest_per_map,
)

__all__ = [
    "BANDS",
    "CS_SPEED",
    "DELTA_MAX",
    "ERR_BAD_DEG",
    "ERR_BINS",
    "Frames",
    "ISO_ZONE",
    "METRICS",
    "MIN_N_DUELS",
    "MIN_N_MATCHES",
    "MIN_WINDOW_MATCHES",
    "PLACE_MIN_N",
    "STATS_VERSION",
    "View",
    "_sum",
    "apply_view",
    "newest_per_map",
    "build_frames",
    "by_band",
    "by_duel_type",
    "by_map",
    "by_weapon",
    "clutches",
    "delta_block",
    "delta_windows",
    "distribution",
    "form",
    "insights",
    "metric_value",
    "multikills",
    "rating_rows",
    "records",
    "summarize",
    "trend",
]
