"""CS2-AimAudit — local CS2 demo analysis. Run: streamlit run app.py

The entry point only: page config, theme, the run context and the page dispatch.
The seven Dashboard analysis pages (overview / shooting / duels /
utility / impact / maps / progress) are one shared shell (views.dashboard)
behind one st.Page each; the match view (?m=, its tabs and the 2D replay)
stays hidden inside matches."""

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
    initial_sidebar_state="auto",
)

theme.inject_theme()


# --------------------------------------------------------- the page bodies
def _page_dashboard(ctx) -> None:
    views.dashboard.render(ctx)


def _dash_page(tab: str):
    """One analysis page: the shared shell with the tab module picked."""

    def _run(ctx) -> None:
        views.dashboard.render_page(ctx, tab)

    return _run


def _page_settings(ctx) -> None:
    views.settings.render(ctx)


def _page_guide(ctx) -> None:
    views.extras.guide(ctx)


def _page_matches(ctx) -> None:
    """The Matches page: the open match's view, or the list (?m decides)."""
    shell.apply_match_url()
    if state.MATCH.get():
        if store.get_demo(state.MATCH.get()) is None:
            state.MATCH.pop()
        else:
            _match(ctx)
            return
    views.matches.render(ctx)


_PAGE_FNS = {
    "dashboard": _page_dashboard,
    "matches": _page_matches,
    "shooting": _dash_page("shooting"),
    "duels": _dash_page("duels"),
    "utility": _dash_page("utility"),
    "impact": _dash_page("impact"),
    "maps": _dash_page("maps"),
    "progress": _dash_page("progress"),
    "settings": _page_settings,
    "guide": _page_guide,
}


def _match(ctx) -> None:
    """The match view: the only pipeline that loads a demo."""
    ctx.drawn_match = state.MATCH.get()  # main() remembers what this run drew
    view = (state.MATCH.get(), state.MATCH_TAB.get())
    switched = ctx.prev_view != view
    st.session_state["_view_drawn"] = view
    slot = st.session_state.get("_body_slot", 0) ^ int(switched)
    st.session_state["_body_slot"] = slot
    head = st.container()
    slots = [st.empty(), st.empty()]
    body = slots[slot].container()

    with head:
        shell.match_shell(ctx)
        shell.open_demo(ctx)
        shell.match_stats(ctx)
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
    ui.format.configure(ctx.t, ctx.name_of)
    ctx.prev_view = st.session_state.pop("_view_drawn", None)
    q = st.session_state.get("dl_queue")
    on_list = state.PAGE.get() == "matches" and not state.MATCH.get()
    if q is not None and q.active() and not on_list:
        q.cancel()
    sq = st.session_state.get("dsh_queue")
    if (
        sq is not None
        and sq.active()
        and state.PAGE.get() not in views.dashboard.DASH_PAGES
    ):
        sq.cancel()
    with st.sidebar:
        views.matches.leave_guard(ctx.t)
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
