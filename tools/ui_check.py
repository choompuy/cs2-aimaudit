"""A dev-only UI check: screenshots of every page at the five breakpoints
and the layout invariants, through a real headless browser. Run it while
developing the Dashboard; it is NOT part of pytest.

    python tools/ui_check.py --data <dir>        # a data dir with synth caches
    python tools/ui_check.py --checklist         # no Playwright? print the
                                                 # manual checklist instead

What it checks per page (390 / 768 / 1280 / 1920 / 2560 px wide):
- no horizontal page scroll (scrollWidth <= clientWidth + 1);
- no ordinary chart taller than ~50% of the viewport;
- the JS console carries no errors;
- a screenshot per (page, width) into ui_check_out/.

Requires `pip install playwright && playwright install chromium` (dev-only,
Windows-friendly). Without Playwright installed, --checklist prints the
manual checklist and the exit code says "skipped"."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

WIDTHS = ((390, 844), (768, 1024), (1280, 800), (1600, 1000), (1920, 1080), (2560, 1440))
PAGES = (
    ("", "dashboard"), ("shooting", "shooting"), ("duels", "duels"),
    ("movement", "movement"), ("utility", "utility"), ("impact", "impact"),
    ("maps", "maps"), ("progress", "progress"), ("matches", "matches"),
)

CHECKLIST = """
ui_check could not run (Playwright / a headless browser is not installed).
Manual checklist instead - per page, at 390 / 768 / 1280 / 1920 / 2560:
 [ ] no horizontal page scroll at any width
 [ ] Overview fits in ~1.5 screens at 1920x1080
 [ ] no ordinary chart taller than ~50% of the viewport
 [ ] the KPI grid reflows: 2 columns on the phone, 3-4 on a laptop, 6 at 1920
 [ ] no raw i18n keys (dc_... / dash_... words in square brackets or alone)
 [ ] no raw floats (decimals longer than 2), no '%%', no weapon names with '_'
 [ ] every chart legend explains every colour
 [ ] the tables scroll sideways inside their own box, the page does not
"""


def manual() -> int:
    print(CHECKLIST)
    return 3


def run(data_dir: str, out: Path, url_base: str) -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is not installed - falling back to the checklist.")
        return manual()

    out.mkdir(exist_ok=True)
    problems: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for w, h in WIDTHS:
            page = browser.new_page(viewport={"width": w, "height": h})
            console = []
            external = []
            page.on("console", lambda m: console.append(m.text) if m.type == "error" else None)
            page.on(
                "request",
                lambda req: external.append(req.url)
                if not req.url.startswith(("http://localhost", "http://127.0.0.1", "data:", "blob:"))
                else None,
            )
            for path, name in PAGES:
                console.clear()
                page.goto(f"{url_base}/{path}", wait_until="networkidle")
                page.wait_for_timeout(1200)
                page.screenshot(path=str(out / f"{name}_{w}.png"), full_page=True)
                # the invariants (E2)
                over = page.evaluate(
                    "() => document.documentElement.scrollWidth"
                    " - document.documentElement.clientWidth"
                )
                if over > 1:
                    problems.append(f"{name} @ {w}px: horizontal scroll ({over}px)")
                tall = page.evaluate(
                    """() => {
  const vh = window.innerHeight;
  let worst = 0;
  for (const el of document.querySelectorAll(
      '[data-testid="stPlotlyChart"] iframe, .stPlotlyChart')) {
    const r = el.getBoundingClientRect();
    if (r.height > 0) worst = Math.max(worst, r.height / vh);
  }
  return worst;
}"""
                )
                if tall > 0.55:
                    problems.append(f"{name} @ {w}px: a chart is {tall:.0%} of the viewport")
                if console:
                    problems.append(f"{name} @ {w}px: console errors: {console[:2]}")
                if external:
                    problems.append(f"{name} @ {w}px: external requests: {external[:3]}")
                    external.clear()
            page.close()
        browser.close()
    if problems:
        print("PROBLEMS:")
        for p in problems:
            print(" -", p)
        return 1
    print(f"all pages clean at {len(WIDTHS)} widths; screenshots in {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", help="the app's data dir (with cached synth matches)")
    ap.add_argument("--out", default="ui_check_out", help="screenshot dir")
    ap.add_argument("--url", default="http://localhost:8501", help="the running app")
    ap.add_argument("--checklist", action="store_true",
                    help="print the manual checklist and exit")
    args = ap.parse_args()
    if args.checklist or not args.data:
        return manual()
    import os

    os.environ["AIMAUDIT_DATA_DIR"] = str(Path(args.data).resolve())
    return run(args.data, Path(args.out), args.url)


if __name__ == "__main__":
    raise SystemExit(main())
