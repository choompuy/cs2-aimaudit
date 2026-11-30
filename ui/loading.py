"""
The app's loading indicator: a progress bar with the current step as its text.

Not st.status: that is an expander (a chevron, a click opens an empty box), and a
finished one stays on the page as a collapsed "Done" row.
"""

from __future__ import annotations

import contextlib
import streamlit as st

try:  # Streamlit's "inside a cached function" flag (see _not_recorded)
    from streamlit.runtime.caching.cached_message_replay import in_cached_function
except ImportError:  # pragma: no cover - another Streamlit version
    in_cached_function = None


@contextlib.contextmanager
def _not_recorded():
    """
    The demo load reports its steps from inside st.cache_data (context.get_demo).
    Streamlit records the elements a cached function draws to replay them on a cache
    hit, and refuses one in a block made outside it. A progress step is no part of the
    cached result: it is drawn as if outside the function (st.status.update does the
    same by sending its delta directly). Without the flag, steps inside a cached
    function are skipped instead.
    """

    if in_cached_function is None:
        yield True
        return
    token = in_cached_function.set(False)
    try:
        yield True
    finally:
        in_cached_function.reset(token)


class Loading:
    """
    A bar in one slot. ``update`` moves it on; ``state="complete"`` or ``"error"``
    takes it off the page (the caller shows the error itself).
    """

    def __init__(self, label: str, value: float = 0.0) -> None:
        self._slot = st.empty()
        self.label = label
        self.value = value
        self.note = ""
        self._draw()

    def update(
        self,
        label: str | None = None,
        *,
        value: float | None = None,
        note: str | None = None,
        state: str | None = None,
    ) -> None:
        if state in ("complete", "error"):
            self.clear()
            return
        if label is not None:
            self.label = label
            self.note = ""
        if note is not None:
            self.note = note
        if value is not None:
            self.value = value
        self._draw()

    def clear(self) -> None:
        with _not_recorded():
            self._slot.empty()

    def _draw(self) -> None:
        text = f"{self.label} · {self.note}" if self.note else self.label
        with _not_recorded():
            self._slot.progress(min(1.0, max(0.0, float(self.value))), text=text)
