"""The layout layer: density CSS, the responsive card grid and content-sized cards.

The grid is Streamlit's own st.grid with the column count fixed to the number
of cards: the cards share the whole row (an "auto" grid keeps empty tracks
for cards that do not exist, so two cards took two thirds of the page) and
wrap to fewer columns when one would fall under their minimum width. Cards
keep their natural content height instead of stretching to the tallest card
in a row, avoiding large empty panels beside compact statistics.
"""

from __future__ import annotations

import streamlit as st

# the grid wraps instead
W_SMALL = 300
W_CHART = 420

_DENSITY_CSS = """
<style>
/* CS2-AimAudit density (ui/layout.py): smaller block gaps so a wide screen
 fits more statistics. The `html` prefix keeps the specificity above the
 app's emotion classes. */
html [data-testid="stVerticalBlock"] { gap: 0.75rem; }
html section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 0.35rem; }
html .stMetric { --metric-bottom-margin: 0.25rem; font-variant-numeric: tabular-nums; }
html [data-testid="stVerticalBlockBorderWrapper"] { min-width: 0; }
</style>
"""


def inject_density() -> None:
    """Draw the density CSS (every run, the one and only mode)."""
    st.markdown(_DENSITY_CSS, unsafe_allow_html=True)


def grid(n: int, min_px: int = W_CHART):
    """A row of n cards sharing the full width; it wraps to fewer columns
 when a card would get narrower than min_px."""
    return st.grid(max(1, min(int(n), 24)), min_column_width=min_px, gap=16)


def card():
    """One card: a bordered container sized to its content."""
    return st.container(border=True, height="content")


def card_footer(*parts: str) -> None:
    """One card's footer: the n, the interval, the caveat - dimmed."""
    line = " · ".join(p for p in parts if p)
    if line:
        st.caption(line)
