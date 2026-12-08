"""The theme system: everything visual derives from theme/tokens.toml.

inject_theme() uses st.markdown: st.html() renders in a sandboxed iframe. Native widgets
read .streamlit/config.toml: after a palette change run tools/sync_theme.py and restart."""

from __future__ import annotations

from . import loader
from .loader import (  # noqa: F401  (re-exported public API)
    DEFAULT_THEME,
    ENV_THEME,
    active_theme,
    available_themes,
    config_theme_dict,
    contrast,
    font_faces,
    tokens,
)

_DIR = loader.DIR
_OVERRIDES = _DIR / "overrides.css"


def tok(path: str, theme: str | None = None) -> str:
    """One design token by dotted path: tok("accent"), tok("tier.good")."""
    return loader.token(path, theme)


# Plotly needs a real colour string; here it stays out of the UI sources
TRANSPARENT = "rgba(0,0,0,0)"


def hexa(hex_color: str, alpha: float) -> str:
    """'#rrggbb' -> 'rgba(r,g,b,a)': a translucent variant of a token colour for
    chart fills (Plotly has no opacity field for fills)."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i: i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def chart_colors() -> list[str]:
    """The categorical palette chart-1..chart-6 of the active theme."""
    return [tok(f"chart-{i}") for i in range(1, 7)]


# Stable metric semantics shared by KPI tiles and chart builders.
METRIC_COLOR = {
    "rating": tok("primary"),
    "kd": tok("secondary"),
    "adr": tok("tertiary"),
    "kast": tok("quaternary"),
}

EVENT_COLOR = {
    "kill": tok("secondary"),
    "death": tok("negative"),
    "win": tok("positive"),
    "loss": tok("negative"),
    "player": tok("primary"),
    "opponent": tok("tertiary"),
}

GRENADE_COLOR = {
    "flash": tok("nade-flash"),
    "smoke": tok("nade-smoke"),
    "he": tok("nade-he"),
    "molotov": tok("nade-molotov"),
    "decoy": tok("nade-decoy"),
}


def css_variables() -> str:
    """:root CSS variables for every token ("tier.good" -> --tier-good)."""
    lines = [":root {"]
    for key, val in tokens().items():
        lines.append(f"  --{key.replace('.', '-')}: {val};")
    lines.append("}")
    return "\n".join(lines)


def overrides_css() -> str:
    """theme/overrides.css — data-testid overrides + tiny component classes."""
    return _OVERRIDES.read_text(encoding="utf-8")


def inject_theme() -> None:
    """Inject the CSS variables and overrides, once per run."""
    import streamlit as st

    st.markdown(
        f"<style>\n{css_variables()}\n\n{overrides_css()}\n</style>",
        unsafe_allow_html=True,
    )


def plotly_template():
    """The shared Plotly template built from tokens ("aimaudit")."""
    import plotly.graph_objects as go

    stack = tok("font.family-stack")
    axis = dict(
        zeroline=False,
        showline=False,
        showgrid=True,
        gridcolor=tok("chart-grid"),
        tickfont=dict(color=tok("chart-axis"), family=stack, size=11),
        title_font=dict(color=tok("text-secondary"), family=stack, size=12),
    )
    layout = go.Layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=stack, size=12, color=tok("text-primary")),
        colorway=chart_colors(),
        hoverlabel=dict(
            bgcolor=tok("surface-hover"),
            bordercolor=tok("border-strong"),
            align="left",
            font=dict(family="Arial, sans-serif", size=12, color=tok("text-primary")),
        ),
        hovermode="closest",
        hoverdistance=24,
        spikedistance=-1,
        xaxis=dict(axis, showgrid=False),
        yaxis=axis,
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            font=dict(family=stack, color=tok("text-secondary")),
        ),
        coloraxis=dict(
            colorbar=dict(
                tickfont=dict(color=tok("chart-axis"), family=stack),
                outlinecolor=tok("border-subtle"),
            )
        ),
    )
    return go.layout.Template(layout=layout)
