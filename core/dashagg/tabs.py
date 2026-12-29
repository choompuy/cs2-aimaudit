"""Everything the Dashboard tabs draw, computed once per filter set."""

from __future__ import annotations

from .shooting import (
    aim_bias_stats,
    hitgroups,
    risky_validation,
    speed_accuracy,
    sprays,
    weapon_ladder,
)
from .losses import classified_share, cond_winrates, loss_causes
from .teamplay import event_timing, isolation, kast_split, role_of, trade_funnel
from .coaching import insights2
from .composites import radar_profile, scores
from .grenades import utility_blocks


def build_tab_data(view, s: dict, bench: dict, by_maps=None) -> dict:
    """Everything the eight Dashboard tabs draw beyond the summary, computed once
 per filter set (the page caches this whole dict). All NaN-safe: a library of
 v3-sized caches (tests) simply draws empty blocks."""
    from core.aggregate import distribution

    ins, focus = insights2(view, s, bench, by_maps)
    return {
        "cond": cond_winrates(view),
        "loss": loss_causes(view),
        "loss_map": loss_causes(view, "map"),
        "loss_side": loss_causes(view, "s"),
        "loss_weapon": loss_causes(view, "w"),
        "classified": classified_share(view),
        "funnel": trade_funnel(view),
        "bias": aim_bias_stats(view),
        "ladder": weapon_ladder(view),
        "sprays": sprays(view),
        "hitgroups": hitgroups(view),
        "speed_acc": speed_accuracy(view),
        "risky_val": risky_validation(view),
        "util": utility_blocks(view),
        "iso": isolation(view),
        "kast": kast_split(view),
        "timing": event_timing(view),
        "role": role_of(view),
        "scores": scores(view, s, bench),
        "radar": radar_profile(view, s, bench),
        "insights": ins,
        "focus": focus,
        "dist_err": distribution(view, "err"),
        "dist_dur": distribution(view, "dur"),
        "dist_spd": distribution(view, "spd"),
        "dist_d": distribution(view, "d"),
        "dyaw_dist": distribution(view, "dy"),
        "dpitch_dist": distribution(view, "dp"),
        "rsec_dist": distribution(view, "rsec"),
    }
