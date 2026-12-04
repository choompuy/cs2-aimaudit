"""CS2-AimAudit — local CS2 demo analysis. Run: streamlit run app.py

The entry point only: page config, theme, the run context and the page dispatch."""

import streamlit as st

import context
import filters_ui
import shell
import state
import store
import theme
import ui.format
import views

st.set_page_config(
    page_title="CS2-AimAudit",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

theme.inject_theme()


# --------------------------------------------------------- the page bodies
# here and not in shell: shell must not import views
def _page_dashboard(ctx) -> None:
    views.dashboard.render(ctx)


def _page_settings(ctx) -> None:
    views.settings.render(ctx)


def _page_guide(ctx) -> None:
    views.extras.guide(ctx)


def _page_matches(ctx) -> None:
    """The Matches page: the open match's view, or the list (?m decides)."""
    shell.apply_match_url()
    if state.MATCH.get():
        if store.get_demo(state.MATCH.get()) is None:
            # the demo left the library: show the list
            state.MATCH.pop()
        else:
            _match(ctx)
            return
    views.matches.render(ctx)


_PAGE_FNS = {
    "dashboard": _page_dashboard,
    "matches": _page_matches,
    "settings": _page_settings,
    "guide": _page_guide,
}


def _match(ctx) -> None:
    """The match view: the only pipeline that loads a demo."""
    # Slots at fixed places, reserved before anything slow runs: the header (filter bar
    # included) and two for the tab body. The header draws a different number of
    # elements per tab (no filter bar on the replay), so without the slots the body
    # would land at another place on every switch, and Streamlit keeps a previous
    # run's elements, faded, until the run ends: the old tab hung under the new one and
    # the page jumped. The body takes turns between its two slots: a switch draws the
    # new tab into the other one and puts an empty element in the old one, which the
    # browser applies at once (an empty followed by a container in the SAME slot would
    # be merged into the container, and a container of the same type keeps the old
    # children). Without a switch the slot stays: an in-tab rerun never blinks. The tab
    # widget's value is already in the session (a click sets it before the run).
    ctx.drawn_match = state.MATCH.get()  # main() remembers what this run drew
    view = (state.MATCH.get(), state.MATCH_TAB.get())
    switched = ctx.prev_view != view  # another tab, another match, from another page
    st.session_state["_view_drawn"] = view
    slot = st.session_state.get("_body_slot", 0) ^ int(switched)
    st.session_state["_body_slot"] = slot
    head = st.container()
    slots = [st.empty(), st.empty()]
    body = slots[slot].container()

    with head:
        shell.match_shell(ctx)
        shell.open_demo(ctx)
        shell.match_stats(ctx)  # the Matches table's summary (free: demo parsed)
        shell.context_bar(ctx)
        ui.format.configure(ctx.t, ctx.name_of)
        filters_ui.render(ctx)
    context.page_metrics(ctx)

    tab = ctx.tab
    with body:
        if tab == "overview":
            views.overview.render(ctx)
        elif tab == "shooting":
            views.shooting.render(ctx)
        elif tab == "duels":
            views.duels.render(ctx)
        elif tab == "utility":
            views.utility.render(ctx)
        elif tab == "map":
            views.map.render(ctx)
        elif tab == "replay":
            views.replay.render(ctx)


def main() -> None:
    """One run: URL state -> the pages -> the active page -> the URL sync."""
    filters_ui.load_url_state()
    ctx = context.Ctx()
    pg = shell.navigation(ctx, _PAGE_FNS)
    # the fmt helpers (ui/format.py) read the run's translator and names
    ui.format.configure(ctx.t, ctx.name_of)
    # what the last run drew in the match view (_match sets it again; any other page
    # leaves it unset, so the next match view starts from a clean body)
    ctx.prev_view = st.session_state.pop("_view_drawn", None)
    # The download queue (views/matches.py) belongs to the Matches list: leaving it (a
    # page link, opening a match) stops the queue - the leave guard asked first.
    q = st.session_state.get("dl_queue")
    on_list = state.PAGE.get() == "matches" and not state.MATCH.get()
    if q is not None and q.active() and not on_list:
        q.cancel()
    # the Dashboard's recompute queue likewise stops when its page is left
    sq = st.session_state.get("dsh_queue")
    if sq is not None and sq.active() and state.PAGE.get() != "dashboard":
        sq.cancel()
    with st.sidebar:
        views.matches.leave_guard(ctx.t)
    # The page body takes turns between two slots, like the match tabs (see _match):
    # on a move to another page or match the old one is emptied at the start of the
    # run instead of staying, faded, under the new one until it ends (the match list
    # under a demo's loading bar for the whole load).
    # Compared: the page about to be drawn (with the open match, on the Matches page)
    # and the one the last run DID draw - remembered after it ran, from what _match
    # drew: a ?m= link picks its match during the run (no move next time), and a list
    # row opens its match through a rerun of the list (a move next time).
    page = state.PAGE.get()
    want = (page, state.MATCH.get() if page == "matches" else None)
    moved = st.session_state.get("_page_drawn") != want
    slot = st.session_state.get("_page_slot", 0) ^ int(moved)
    st.session_state["_page_slot"] = slot
    slots = [st.empty(), st.empty()]
    try:
        with slots[slot].container():
            pg.run()
    finally:
        st.session_state["_page_drawn"] = (page, ctx.drawn_match)
    shell.sync_nav_url()


main()
