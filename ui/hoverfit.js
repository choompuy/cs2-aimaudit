// Plotly places a hover label's TEXT from getBoundingClientRect measurements of the page
// (screen space, through the inverse of every ancestor's CSS transform) and its BOX from
// the label's own SVG geometry. Where the two disagree (browser zoom, OS scaling, a
// transformed or zoomed ancestor, a stale cached transform) the text leaves its box and
// lands far above it. Here every hover label is checked in its own SVG coordinates
// (getBBox, immune to all of that) and its text moved back into the middle of its box.
// Mounted once per page from the sidebar (shell.navigation); one observer per document.

function fitLabel(g) {
  const box = g.querySelector(":scope > path");
  if (!box) return;
  const P = box.getBBox();
  if (!P.height) return;
  g.querySelectorAll(":scope > text").forEach((tx) => {
    const T = tx.getBBox();
    if (!T.height) return;
    if (T.y >= P.y - 1 && T.y + T.height <= P.y + P.height + 1) return;
    const dy = P.y + P.height / 2 - (T.y + T.height / 2);
    // positionText puts the same y on the <text> and on each line's <tspan>
    [tx, ...tx.querySelectorAll("tspan[y]")].forEach((n) => {
      const y = parseFloat(n.getAttribute("y"));
      n.setAttribute("y", String((Number.isFinite(y) ? y : 0) + dy));
    });
  });
}

const LABEL = ".hoverlayer > g.hovertext, .hoverlayer > g.axistext";

export default function () {
  if (window.__aaHoverFit) return;
  window.__aaHoverFit = true;
  // Plotly redraws a label's text (new tspans) on every hover; the observer runs as a
  // microtask after the whole synchronous hover pass, before the frame is painted
  new MutationObserver((records) => {
    const labels = new Set();
    records.forEach((r) => {
      const t = r.target.nodeType === 1 ? r.target : r.target.parentElement;
      if (!t || !t.closest || !t.closest(".hoverlayer")) return;
      const g = t.closest(LABEL);
      if (g) labels.add(g);
      else if (t.classList.contains("hoverlayer")) {
        t.querySelectorAll(":scope > g.hovertext, :scope > g.axistext").forEach((x) => labels.add(x));
      }
    });
    labels.forEach(fitLabel);
  }).observe(document.body, { childList: true, subtree: true, characterData: true });
}
