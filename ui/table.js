// the 2D replay's kill / death marks (Lucide, ISC): a crosshair, a skull - the
// game's own skull silhouette when the icon set is installed
const MARK_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">';
const MARKS = {
  kill: MARK_SVG + '<circle cx="12" cy="12" r="9"/><path d="M22 12h-4M6 12H2M12 6V2M12 22v-4"/></svg>',
  death: MARK_SVG + '<path d="m12.5 17-.5-1-.5 1h1z"/><path d="M15 22a1 1 0 0 0 1-1v-1a2 2 0 0 0 1.56-3.25 8 8 0 1 0-11.12 0A2 2 0 0 0 8 20v1a1 1 0 0 0 1 1z"/><circle cx="15" cy="12" r="1"/><circle cx="9" cy="12" r="1"/></svg>',
};

// A linked st.plotly_chart(key=...): its scatter points carry the row key in
// customdata[0]. While a row is under the pointer only that row's points show. Traces
// with meta.pool hold the rows outside the page's pick: transparent and without hover
// (the server draws them so), they appear at opacity meta.op just for the hovered row.
// SVG scatter only; the state is re-applied after every Plotly redraw (resize, zoom).
const plotOf = (key) => document.querySelector(".st-key-" + key + " .js-plotly-plot");

function plotApply(gd) {
  const hov = gd.__aaHov;
  gd.querySelectorAll(".scatterlayer .trace").forEach((g) => {
    const cd0 = g.__data__ && g.__data__[0];
    const tr = cd0 && cd0.trace;
    if (!tr || !tr.customdata) return;
    if (tr.meta && tr.meta.pool) g.style.opacity = hov != null ? String(tr.meta.op) : "0";
    g.querySelectorAll("path.point").forEach((p) => {
      const row = p.__data__ ? tr.customdata[p.__data__.i] : null;
      p.style.display = hov == null || (row && row[0] === hov) ? "" : "none";
    });
  });
}

// the chart may render after the table, so look for it a while
function plotLink(key, tries = 40) {
  const gd = plotOf(key);
  if (!gd) {
    if (tries > 0) setTimeout(() => plotLink(key, tries - 1), 150);
    return;
  }
  gd.__aaHov = null;
  if (!gd.__aaHooked && typeof gd.on === "function") {
    gd.on("plotly_afterplot", () => plotApply(gd));
    gd.__aaHooked = true;
  }
  plotApply(gd);
}

function plotHover(key, k) {
  const gd = plotOf(key);
  if (!gd) return;
  gd.__aaHov = k;
  plotApply(gd);
}

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const markEl = (raw) => {
    if (raw === "death" && data.icons && data.icons.skull) {
      const im = el("span", "mk ic");
      im.style.setProperty("--ico", 'url("' + data.icons.skull[0] + '")');
      im.style.setProperty("--ar", "1");
      return im;
    }
    if (!MARKS[raw]) return null;
    const m = el("span", "mk");
    m.innerHTML = MARKS[raw];
    return m;
  };
  const root = parentElement;
  const S = root.__aa || (root.__aa = { sig: "", col: -1, dir: 0, top: 0, left: 0 });
  let host = root.querySelector(".aa-host");
  if (!host) {
    host = document.createElement("div");
    host.className = "aa-host";
    root.appendChild(host);
  }
  const sig = data.cols.map((c) => c.k).join("|") + "#" + (data.chk ? "1" : "0");
  if (sig !== S.sig) { S.sig = sig; S.col = -1; S.dir = 0; S.top = 0; S.left = 0; }
  // tables of one sync group (data.sync) share the sort: by column key, so a
  // header click in one re-sorts the others, and a table drawn later (another
  // mode, a rerun) starts sorted the same way
  const G = data.sync || "";
  const bus = window.__aaSort || (window.__aaSort = {});
  const adopt = () => {
    const b = bus[G];
    if (!b) return;
    const ci = b.k == null ? -1 : data.cols.findIndex((c) => c.k === b.k);
    S.col = ci; S.dir = ci < 0 ? 0 : b.dir;
  };
  if (G) adopt();
  root.__aaSync = G;
  root.__aaApply = () => { if (root.isConnected) { adopt(); draw(); } };
  if (!root.__aaSortHook) {
    root.__aaSortHook = true;
    window.addEventListener("aa-sort", (e) => {
      if (e.detail.src !== root && root.__aaSync && root.__aaSync === e.detail.g) root.__aaApply();
    });
  }
  // the checkbox selection: S.checked is the live set, re-synced from the
  // payload whenever the app-side state changed behind our back (a rerun
  // the JS toggle itself triggered lands here with the same set - no reset)
  const checkedSig = (data.checked || []).join("\n");
  if (S.checkedSig !== checkedSig) {
    S.checkedSig = checkedSig;
    S.checked = new Set(data.checked || []);
  } else if (!S.checked) {
    S.checked = new Set(data.checked || []);
  }
  const reportChecked = () => setTriggerValue("checked", Array.from(S.checked).join("\n"));

  const firstDir = (c) => (c.f === "asc" ? 1 : -1);
  function ordered() {
    const rows = data.rows.slice();
    if (S.col < 0) return rows;
    const ci = S.col, dir = S.dir;
    rows.sort((a, b) => {
      const x = a.c[ci][0], y = b.c[ci][0];
      if (x == null && y == null) return a.i - b.i;
      if (x == null) return 1;
      if (y == null) return -1;
      const r = typeof x === "number" && typeof y === "number"
        ? x - y
        : String(x).localeCompare(String(y), undefined, { numeric: true, sensitivity: "base" });
      return r === 0 ? a.i - b.i : r * dir;
    });
    return rows;
  }

  function onHeader(ci) {
    const c = data.cols[ci];
    if (S.col !== ci) { S.col = ci; S.dir = firstDir(c); }
    else if (S.dir === firstDir(c)) { S.dir = -S.dir; }
    else { S.col = -1; S.dir = 0; }
    draw();
    if (G) {
      bus[G] = { k: S.col < 0 ? null : data.cols[S.col].k, dir: S.dir };
      window.dispatchEvent(new CustomEvent("aa-sort", { detail: { g: G, src: root } }));
    }
  }

  function draw() {
    const prev = host.querySelector(".aa-wrap");
    if (prev) { S.top = prev.scrollTop; S.left = prev.scrollLeft; }
    const wrap = el("div", "aa-wrap");
    // 0 = no cap: the page scrolls, never a second scrollbar inside it
    if (data.maxh > 0) wrap.style.maxHeight = data.maxh + "px";
    if (!data.rows.length) {
      wrap.appendChild(el("div", "aa-empty", data.empty || ""));
      host.replaceChildren(wrap);
      return;
    }
    const table = el("table", "aa-t" + (data.tint ? " tint" : "") + (G ? " fixed" : ""));
    // synced tables stack on one page: the same columns get the same widths in
    // every one of them, never sized by their own content
    if (G) table.style.minWidth = "calc(12rem + " + (data.cols.length - 1) + " * 5.5rem)";
    const trh = el("tr");
    if (data.chk) {
      // the header checkbox toggles every checkable row at once; the
      // dash marks the in-between state
      const th = el("th", "chk");
      const all = el("input");
      all.type = "checkbox";
      const keys = data.rows.filter((r) => r.ck).map((r) => r.k);
      const on = keys.filter((k) => S.checked.has(k)).length;
      all.checked = keys.length > 0 && on === keys.length;
      all.indeterminate = on > 0 && on < keys.length;
      all.addEventListener("click", (e) => e.stopPropagation());
      all.addEventListener("change", () => {
        if (all.checked) keys.forEach((k) => S.checked.add(k));
        else keys.forEach((k) => S.checked.delete(k));
        reportChecked();
        draw();
      });
      th.appendChild(all);
      trh.appendChild(th);
    }
    data.cols.forEach((c, ci) => {
      const th = el("th", [c.b ? "bar" : "", c.s ? "stick" : ""].join(" ").trim());
      th.appendChild(el("span", "lbl", c.l));
      const active = S.col === ci;
      th.appendChild(el("span", "arrow", active && S.dir === 1 ? "\u25B2" : "\u25BC"));
      if (active) th.setAttribute("aria-sort", S.dir === 1 ? "ascending" : "descending");
      if (c.h) th.title = c.h;
      if (c.mw) th.style.minWidth = th.style.width = c.mw + "rem";
      th.tabIndex = 0;
      th.addEventListener("click", () => onHeader(ci));
      th.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onHeader(ci); }
      });
      trh.appendChild(th);
    });
    const thead = el("thead");
    thead.appendChild(trh);
    const tbody = el("tbody");
    const sels = new Set(Array.isArray(data.sel) ? data.sel : data.sel == null ? [] : [data.sel]);
    // announce the row under the pointer to whoever previews it (ui/hitbody.js), and
    // keep only its points in the linked charts
    const hover = (k) => {
      if (data.hov) window.dispatchEvent(new CustomEvent("aa-hover", { detail: { ch: data.hov, k } }));
      (data.hovp || []).forEach((key) => plotHover(key, k));
    };
    (data.hovp || []).forEach((key) => plotLink(key));
    if (data.hov || (data.hovp || []).length) tbody.addEventListener("mouseleave", () => hover(null));
    ordered().forEach((r) => {
      const cls = [];
      if (r.s) cls.push("stripe", "stripe-" + r.s);
      if (sels.has(r.i)) cls.push("sel");
      if (data.click) cls.push("clk");
      const tr = el("tr", cls.join(" "));
      if (data.hov || (data.hovp || []).length) tr.addEventListener("mouseenter", () => hover(r.k));
      if (data.click) {
        tr.tabIndex = 0;
        const go = () => {
          // a row that leaves the page while something must not be interrupted
          // asks first (views/matches.py: the download queue); a yes drops that
          // page's leave guard, so it does not ask again
          if (r.cf) {
            if (!window.confirm(r.cf)) return;
            if (window.__aaDl) window.__aaDl.active = false;
          }
          setTriggerValue("clicked", r.i);
        };
        tr.addEventListener("click", go);
        tr.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
      }
      if (data.chk) {
        const td = el("td", "chk");
        if (r.ck) {
          const box = el("div", "cell chk");
          const cb = el("input");
          cb.type = "checkbox";
          cb.checked = S.checked.has(r.k);
          cb.addEventListener("click", (e) => e.stopPropagation());
          cb.addEventListener("change", () => {
            if (cb.checked) S.checked.add(r.k); else S.checked.delete(r.k);
            reportChecked();
            draw();
          });
          box.appendChild(cb);
          td.appendChild(box);
        }
        tr.appendChild(td);
      }
      r.c.forEach((cell, ci) => {
        const c = data.cols[ci];
        const td = el("td", [c.b ? "bar" : "", c.s ? "stick" : ""].join(" ").trim());
        const box = el("div", "cell tone-" + c.tn);
        if (cell[2] != null && cell[2] > 0.004) {
          const fill = el("div", "bar-fill");
          fill.style.width = (cell[2] * 100).toFixed(1) + "%";
          box.appendChild(fill);
        }
        const ico = c.t === "icon" && cell[0] && data.icons && data.icons[cell[0]];
        if (ico) {
          // icon only: the name is the tooltip (title + aria-label), never
          // visible text next to the silhouette
          const im = el("span", "ic");
          im.style.setProperty("--ico", 'url("' + ico[0] + '")');
          im.style.setProperty("--ar", String(ico[1] && ico[2] ? (ico[1] / ico[2]) : 3));
          im.title = cell[1];
          im.setAttribute("aria-label", cell[1]);
          im.setAttribute("role", "img");
          box.appendChild(im);
          if (c.n) box.appendChild(el("span", "val nm", cell[1]));
        } else if (c.t === "badge" && cell[1] !== "") {
          const bd = el("span", "badge" + (cell[3] ? " tone-" + cell[3] : ""));
          const mk = c.mk ? markEl(cell[0]) : null;
          if (mk) bd.appendChild(mk);
          bd.appendChild(document.createTextNode(cell[1]));
          box.appendChild(bd);
        } else {
          const val = el("span", "val", cell[1]);
          if (cell[4] != null) val.style.color = gradeColor(cell[4]);
          // cut by the CSS max-width: the whole text as the tooltip
          val.addEventListener("mouseenter", () => {
            if (val.scrollWidth > val.clientWidth) val.title = cell[1];
          });
          box.appendChild(val);
        }
        td.appendChild(box);
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
    table.appendChild(thead);
    table.appendChild(tbody);
    wrap.appendChild(table);
    host.replaceChildren(wrap);
    wrap.scrollTop = S.top;
    wrap.scrollLeft = S.left;
  }
  draw();
}
