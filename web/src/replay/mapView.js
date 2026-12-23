// The map view: radar images, the canvas size and level panels, zoom and pan.
import { rgba } from './helpers.js'
import { CMP_W, DPR, NARROW_W } from './constants.js'

export function createMapView({
  C,
  S,
  box,
  clearClock,
  ctl,
  ctx,
  cvs,
  d,
  draw,

  imgs,
  left,
  right,
  root,
  roundsEl,
  sizeCharts,
  tl,
  track,
  twoPanels,
  wrap,
  live,
}) {
  // The art differs a lot in brightness from map to map: it is brought to one
  // level, where the markers stand out and the walls are still readable.
  const toned = [],
    bounds = [],
    RADAR_LEVEL = 0.4
  function prepRadar(im, i) {
    const n = im.naturalWidth,
      m = im.naturalHeight
    if (!n || !m) return
    let bright = 0.8
    try {
      const K = 128,
        sc = document.createElement('canvas')
      sc.width = K
      sc.height = K
      const sx = sc.getContext('2d')
      sx.drawImage(im, 0, 0, K, K)
      const px = sx.getImageData(0, 0, K, K).data
      let x0 = K,
        y0 = K,
        x1 = -1,
        y1 = -1,
        sum = 0,
        cnt = 0
      for (let y = 0; y < K; y++)
        for (let q = 0; q < K; q++) {
          const o = (y * K + q) * 4
          if (px[o + 3] < 40) continue
          if (q < x0) x0 = q
          if (q > x1) x1 = q
          if (y < y0) y0 = y
          if (y > y1) y1 = y
          const l = (0.299 * px[o] + 0.587 * px[o + 1] + 0.114 * px[o + 2]) / 255
          if (l > 0.06) {
            sum += l
            cnt += 1
          } // the black gaps are not the art
        }
      if (x1 > x0 && y1 > y0) bounds[i] = [x0 / K, y0 / K, (x1 + 1) / K, (y1 + 1) / K]
      if (cnt) bright = Math.max(0.6, Math.min(1.6, RADAR_LEVEL / (sum / cnt)))
    } catch (e) {
      /* the whole image then, at a fixed brightness */
    }
    const c = document.createElement('canvas')
    c.width = n
    c.height = m
    const x = c.getContext('2d')
    const canFilter = typeof x.filter === 'string'
    if (canFilter) x.filter = 'saturate(0.5) brightness(' + bright.toFixed(2) + ')'
    // without the outermost pixels: some images carry a thin frame there
    x.drawImage(im, 2, 2, n - 4, m - 4, 2, 2, n - 4, m - 4)
    if (!canFilter && bright < 1) {
      x.globalCompositeOperation = 'source-atop'
      x.fillStyle = rgba(C.bg, 1 - bright)
      x.fillRect(0, 0, n, m)
    }
    toned[i] = c
  }
  const loadImg = (uri, i) => {
    const im = new Image()
    imgs[i] = im
    im.addEventListener('load', () => {
      prepRadar(im, i)
      layout()
      draw()
    })
    if (uri) im.src = uri
  }
  if (d.radar) {
    loadImg(d.radar.png, 0)
    if (twoPanels) loadImg(d.radar.lo, 1)
  }
  let W = 600,
    H = 420,
    panels = [],
    lvl = [],
    lastW = 0,
    lastBW = 0,
    lastVH = 0,
    lastWH = 0,
    lastAbove = -1,
    lastUnder = -1

  // how far the player starts from the top of the page (not of the viewport: a
  // scrolled page must not give a taller map)
  function aboveOf() {
    const top = box.getBoundingClientRect().top + (window.scrollY || 0)
    return Math.max(0, Math.min(400, top))
  }

  function containerHeight() {
    const rect = root.getBoundingClientRect()
    return Math.max(600, rect.height)
  }

  function layout() {
    // the single-column layout depends on the WIDTH OF THE WHOLE PLAYER, not
    // on the canvas (the canvas shrinks and grows with the columns: measuring
    // it would flip the layout back and forth at the threshold)
    const bw = box.getBoundingClientRect().width
    lastBW = bw
    box.classList.toggle('narrow', bw > 0 && bw < NARROW_W)
    box.classList.toggle('cmp', bw > 0 && bw < CMP_W)
    const r = wrap.getBoundingClientRect()
    W = Math.max(240, wrap.clientWidth || r.width)
    lastW = W
    // the map fills the wrap: the flex column leaves it everything the
    // controls and the rounds row do not take. On a phone the panels stack
    // under the map inside the same (scrolling) frame, so the map keeps a
    // content height there instead of filling the wrap.
    const vh = containerHeight()
    lastVH = vh
    const narrow = box.classList.contains('narrow')
    const under = ctl.offsetHeight + tl.offsetHeight + roundsEl.offsetHeight || 200
    const above = aboveOf()
    lastAbove = above
    lastUnder = under
    clearClock()
    const wrapH = wrap.clientHeight || r.height
    lastWH = wrapH
    H = narrow ? Math.max(300, Math.min(Math.round(W * 0.85), wrapH)) : Math.max(300, Math.round(wrapH))
    const k = DPR()
    cvs.width = Math.round(W * k)
    cvs.height = Math.round(H * k)
    cvs.style.height = H + 'px'
    ctx.setTransform(k, 0, 0, k, 0, 0)
    // zoom/pan survive a relayout AND a round switch: only the base placement is recomputed
    const mk = (i, ox, oy, fit) => {
      const v = S.view[i] || (S.view[i] = { z: 1, dx: 0, dy: 0 })
      panels[i] = { ox: ox, oy: oy, fit: fit, v: v }
    }
    // the map sits in the space BETWEEN the side panels, unless they leave too
    // little of it - then it goes under them
    let x0 = narrow || !S.panel ? 0 : left.offsetWidth || 0
    let x1 = W - (narrow || !S.dpanel ? 0 : right.offsetWidth || 0)
    const lack = Math.min(W, 360) - (x1 - x0)
    if (lack > 0) {
      x0 = Math.max(0, x0 - lack / 2)
      x1 = Math.min(W, x1 + lack / 2)
    }
    // the round clock: on top, in the middle of the map's free space
    live.hud.style.left =
      Math.round(narrow ? W / 2 : ((S.panel ? left.offsetWidth || 0 : 0) + W - (S.dpanel ? right.offsetWidth || 0 : 0)) / 2) + 'px'
    if (d.radar) {
      const n = twoPanels ? 2 : 1
      const aw = x1 - x0,
        size = d.radar.size,
        pad = 14,
        top = n > 1 ? 24 : 0
      // the same part of both levels, so they keep one scale
      const b = [0, 1].slice(0, n).map((i) => bounds[i] || [0, 0, 1, 1])
      const bx0 = Math.min(...b.map((q) => q[0])) * size,
        by0 = Math.min(...b.map((q) => q[1])) * size
      const bw2 = Math.max(...b.map((q) => q[2])) * size - bx0,
        bh2 = Math.max(...b.map((q) => q[3])) * size - by0
      // two levels: side by side or one under the other, whichever is bigger
      const fitOf = (cols, rows) => Math.min((aw / cols - 2 * pad) / bw2, (H / rows - 2 * pad - top) / bh2)
      const rows = n > 1 && fitOf(1, 2) > fitOf(2, 1) ? 2 : 1,
        cols = n / rows
      const fit = fitOf(cols, rows)
      for (let i = 0; i < n; i++) {
        const cx = x0 + (aw / cols) * ((rows > 1 ? 0 : i) + 0.5)
        const y0 = (H / rows) * (rows > 1 ? i : 0),
          cy = y0 + (H / rows + top) / 2
        mk(i, cx - (bx0 + bw2 / 2) * fit, cy - (by0 + bh2 / 2) * fit, fit)
        lvl[i] = { x: cx, y: cy, ty: y0 + 20 }
      }
    } else if (d.gridb) {
      const g = d.gridb
      const fit = Math.min((x1 - x0) / (g.maxx - g.minx), H / (g.maxy - g.miny))
      mk(0, (x0 + x1) / 2 - ((g.maxx - g.minx) * fit) / 2, (H - (g.maxy - g.miny) * fit) / 2, fit)
    }
    sizeCharts()
  }
  function toPx(level, x, y) {
    const p = panels[level] || panels[0] || { ox: 0, oy: 0, fit: 1, v: { z: 1, dx: 0, dy: 0 } }
    if (d.radar) {
      const kk = d.radar.size / 1024
      const u = ((x - d.radar.pos_x) / d.radar.scale) * kk
      const v = ((d.radar.pos_y - y) / d.radar.scale) * kk
      return [p.ox + p.v.dx + u * p.fit * p.v.z, p.oy + p.v.dy + v * p.fit * p.v.z]
    }
    const g = d.gridb
    return [p.ox + p.v.dx + (x - g.minx) * p.fit * p.v.z, p.oy + p.v.dy + (g.maxy - y) * p.fit * p.v.z]
  }
  function resetView() {
    for (const p of panels) {
      if (p) {
        p.v.z = 1
        p.v.dx = 0
        p.v.dy = 0
      }
    }
    draw()
  }
  const panelAt = (mx, my) => (twoPanels && lvl[1] && Math.hypot(mx - lvl[1].x, my - lvl[1].y) < Math.hypot(mx - lvl[0].x, my - lvl[0].y) ? 1 : 0)

  // wheel = zoom (around the cursor), LMB drag = pan, dblclick = reset
  cvs.addEventListener(
    'wheel',
    (e) => {
      e.preventDefault()
      const p = panels[panelAt(e.offsetX, e.offsetY)]
      if (!p) return
      const z2 = Math.max(0.6, Math.min(14, p.v.z * (e.deltaY < 0 ? 1.18 : 1 / 1.18)))
      const kk = z2 / p.v.z
      const ax = e.offsetX - p.ox,
        ay = e.offsetY - p.oy
      p.v.dx = ax - (ax - p.v.dx) * kk
      p.v.dy = ay - (ay - p.v.dy) * kk
      p.v.z = z2
      draw()
    },
    { passive: false },
  )
  let pan = null
  cvs.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return
    pan = { x: e.offsetX, y: e.offsetY, i: panelAt(e.offsetX, e.offsetY) }
    try {
      cvs.setPointerCapture(e.pointerId)
    } catch (err) {
      /* ignore */
    }
    wrap.classList.add('dragging')
  })
  cvs.addEventListener('pointermove', (e) => {
    if (!pan) return
    const p = panels[pan.i]
    if (p) {
      p.v.dx += e.offsetX - pan.x
      p.v.dy += e.offsetY - pan.y
    }
    pan.x = e.offsetX
    pan.y = e.offsetY
    draw()
  })
  const endPan = () => {
    pan = null
    wrap.classList.remove('dragging')
  }
  cvs.addEventListener('pointerup', endPan)
  cvs.addEventListener('pointercancel', endPan)
  cvs.addEventListener('dblclick', resetView)
  // a click on the map hands the keyboard to the timeline: Space, the arrows,
  // [ ] (on click: the press itself moves the focus away after its handlers)
  cvs.addEventListener('click', () => {
    try {
      track.focus({ preventScroll: true })
    } catch (err) {
      /* ignore */
    }
  })

  return {
    aboveOf,
    layout,
    lvl,
    panels,
    resetView,
    toPx,
    toned,
    get H() {
      return H
    },
    get W() {
      return W
    },
    get lastAbove() {
      return lastAbove
    },
    get lastBW() {
      return lastBW
    },
    get lastUnder() {
      return lastUnder
    },
    get lastVH() {
      return lastVH
    },
    get lastW() {
      return lastW
    },
    get lastWH() {
      return lastWH
    },
    get pan() {
      return pan
    },
  }
}
