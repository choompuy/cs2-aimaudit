// The duel panel: live aim numbers, chart and held keys of both duelists.
import { DPR, ERR_MAX, KEY_ALWAYS, KEY_GROUP, fmtT } from './constants.js'
import { el, rgba } from './helpers.js'

// `live` reads the player state that changes while it runs: playing, sel, t
export function createDuelPanel({ C, FF, P, T0, THR, d, duelAt, duelWrap, iconEl, iconH, lab, seek, setPlaying, sideCol, wl, live }) {
  const LANE_H = 11,
    LANE_GAP = 5,
    LANE_TOP = 10
  const keyLabel = (k) => String(lab['k_' + k] || k).replace(/\s*\(.*\)\s*$/, '')
  function duelLanes(z, pis) {
    const keys = d.keys || []
    if (!keys.length || !pis.some((pi) => pi >= 0 && P[pi] && P[pi].kb)) return []
    const j0 = Math.max(0, sampleIdx(z.a)),
      j1 = sampleIdx(z.b)
    let used = 0
    for (const pi of pis) {
      const kb = pi >= 0 && P[pi] ? P[pi].kb : null
      if (kb) for (let j = j0; j <= j1 && j < kb.length; j++) used |= kb[j] || 0
    }
    const out = []
    let y = LANE_TOP,
      grp = null
    keys.forEach((k, bit) => {
      if (!KEY_ALWAYS[k] && !((used >> bit) & 1)) return
      const g = KEY_GROUP[k] != null ? KEY_GROUP[k] : 3
      if (grp != null && g !== grp) y += LANE_GAP
      grp = g
      out.push({ k: k, bit: bit, g: g, y: y, label: keyLabel(k) })
      y += LANE_H
    })
    out.h = out.length ? y + 2 : 0
    return out
  }

  // ---------- the duel panel: live aim numbers + chart + keys of BOTH duelists ----------------------------
  let dp = null // { sel, cols: [...] } of the selected duel
  const sampleIdx = (tick) => Math.round((tick - d.t0) / d.step)
  function telAt(tel, who, key, tick) {
    if (!tel) return null
    const arr = tel[who] && tel[who][key]
    if (!arr) return null
    const j = sampleIdx(tick) - tel.i0
    return j >= 0 && j < arr.length ? arr[j] : null
  }
  function buildDuelHeader(z) {
    const head = el('div', 'rr-dph')
    head.appendChild(el('span', 'rr-dpt', lab.duel_panel || 'Duel aim'))
    if (z.first) {
      const fl = { killer: lab.first_killer, victim: lab.first_victim, simultaneous: lab.first_sim }
      if (fl[z.first]) head.appendChild(el('span', 'rr-dpf', fl[z.first]))
    }
    if (z.dist != null) head.appendChild(el('span', 'rr-dpf', (lab.tel_dist || 'distance') + ' ' + z.dist + ' u'))
    // the duel's weapon: the silhouette between the duelists' names, its
    // localized name as the tooltip (text only when icons are missing)
    const wh = el('span', 'rr-dpw')
    const wIco = iconEl(z.w, wl(z.w), iconH(z.w, 23, 18))
    if (wIco) wh.appendChild(wIco)
    else if (z.w) wh.appendChild(document.createTextNode(wl(z.w) || z.w))
    wh.title = wl(z.w) || z.w || ''
    if (z.w) head.appendChild(wh)
    duelWrap.appendChild(head)
  }

  // dragging on a chart scrubs the round clock over the duel's window
  function bindScrub(cv, z) {
    const seekFrom = (e) => {
      const r = cv.getBoundingClientRect(),
        g = (dp && dp.gut) || 0
      const f = Math.max(0, Math.min(1, (e.clientX - r.left - g) / Math.max(1, r.width - g)))
      seek(Math.round(z.a + f * (z.b - z.a)))
    }
    let down = false
    cv.addEventListener('pointerdown', (e) => {
      e.preventDefault()
      down = true
      if (live.playing) setPlaying(false)
      try {
        cv.setPointerCapture(e.pointerId)
      } catch (err) {
        /* ignore */
      }
      seekFrom(e)
    })
    cv.addEventListener('pointermove', (e) => {
      if (down) seekFrom(e)
    })
    cv.addEventListener('pointerup', () => {
      down = false
    })
    cv.addEventListener('pointercancel', () => {
      down = false
    })
  }

  // one duelist's column: name, the live numbers, the first-shot line, the chart
  function buildDuelColumn(sd, tel, vmax, z) {
    const p = sd.pi >= 0 ? P[sd.pi] : null
    const col = el('div', 'rr-dcol')
    const nm = el('div', 'rr-dnm')
    const nspan = el('b', null, sd.name)
    nspan.style.color = sideCol(p ? p.side : '?')
    nm.append(nspan, el('span', 'rr-drole', sd.role))
    col.appendChild(nm)
    const stats = el('div', 'rr-dst')
    const cell = (key, label) => {
      const c = el('div', 'rr-dcell')
      const v = el('b', 'rr-dv', '\u2014')
      c.append(el('span', 'rr-dl', label), v)
      stats.appendChild(c)
      return v
    }
    const live = {
      sp: cell('sp', lab.tel_speed || 'speed'),
      tn: cell('tn', lab.tel_turn || 'turn'),
      er: cell('er', lab.tel_err || 'aim error'),
    }
    col.appendChild(stats)
    // what the duels table measured at THIS player's first shot
    const fb = []
    if (sd.ft != null) fb.push((lab.tel_first || 'first shot') + ' ' + fmtT((sd.ft - T0) / d.tr))
    if (sd.sp != null)
      fb.push(
        sd.sp +
          ' ' +
          (lab.u_s || 'u/s') +
          (THR != null ? ' (' + (sd.sp > THR ? lab.tel_moving || 'moving' : lab.tel_standing || 'standing') + ')' : ''),
      )
    if (sd.er != null) fb.push(sd.er + '\u00B0')
    if (sd.sh != null) fb.push((lab.tel_shots || 'shots') + ': ' + sd.sh)
    if (fb.length) col.appendChild(el('div', 'rr-dfs', fb.join(' \u00B7 ')))
    let cv = null,
      cx = null
    if (tel) {
      cv = document.createElement('canvas')
      cv.className = 'rr-dcv'
      col.appendChild(cv)
      cx = cv.getContext('2d')
      bindScrub(cv, z)
    }
    return { col: col, entry: { side: sd, live: live, cv: cv, cx: cx, vmax: vmax, p: p } }
  }

  // legend of the chart lines
  function buildDuelLegend() {
    const lg = el('div', 'rr-dleg')
    const mk = (cls, col, text) => {
      const s = el('span')
      const i = el('i', cls)
      i.style.background = col
      s.append(i, ' ' + text)
      return s
    }
    lg.append(mk('rr-legline', C.text, lab.tel_leg_speed || 'speed'), mk('rr-legline', C.acc, lab.tel_leg_err || 'aim error'))
    lg.append(mk('rr-legline tick', C.text, lab.tel_leg_shot || 'shot'), mk('rr-legline tick', C.good, lab.tel_first || 'first shot'))
    if (THR != null) lg.append(mk('rr-legdash', C.text2, (lab.tel_leg_thr || 'moving threshold') + ' ' + Math.round(THR)))
    duelWrap.appendChild(lg)
  }

  function buildDuelPanel() {
    duelWrap.replaceChildren()
    dp = null
    const z = duelAt(live.sel)
    if (!z) {
      duelWrap.classList.add('hid')
      return
    }
    dp = { sel: live.sel, cols: [], lanes: duelLanes(z, [z.ki, z.vi]) }
    const tel = z.tel || null
    const sides = [
      { who: 'k', pi: z.ki, name: z.kn, role: lab.role_killer || 'killer', sp: z.ksp, er: z.ker, sh: z.ksh, ft: z.kft },
      { who: 'v', pi: z.vi, name: z.vn, role: lab.role_victim || 'victim', sp: z.vsp, er: z.ver, sh: z.vsh, ft: z.vft },
    ]
    // one speed scale for both charts, so the two duelists are comparable
    let vmax = Math.max(250, THR != null ? THR * 3 : 0)
    if (tel) for (const w of ['k', 'v']) for (const v of tel[w].sp) if (v != null && v > vmax) vmax = v
    vmax = Math.ceil(vmax / 50) * 50
    buildDuelHeader(z)
    const cols = el('div', 'rr-dpc')
    duelWrap.appendChild(cols)
    for (const sd of sides) {
      const built = buildDuelColumn(sd, tel, vmax, z)
      cols.appendChild(built.col)
      dp.cols.push(built.entry)
    }
    // legend of the chart lines
    if (tel) buildDuelLegend()
    duelWrap.classList.remove('hid')
    sizeCharts()
  }
  function sizeCharts() {
    if (!dp) return
    const k = DPR()
    // the lane labels' gutter: the chart starts after it too, so both share one time axis
    let gut = 0
    if (dp.lanes.length && dp.cols[0] && dp.cols[0].cx) {
      const m = dp.cols[0].cx
      m.font = '600 11px ' + FF
      for (const ln of dp.lanes) gut = Math.max(gut, m.measureText(ln.label).width)
      gut = Math.ceil(gut) + 10
    }
    dp.gut = gut
    for (const c of dp.cols) {
      if (!c.cv) continue
      const w = Math.max(160, Math.round(c.cv.getBoundingClientRect().width || 300))
      c.w = w
      c.h = 124 + (dp.lanes.h || 0)
      c.cv.width = Math.round(w * k)
      c.cv.height = Math.round(c.h * k)
      c.cv.style.height = c.h + 'px'
      c.cx.setTransform(k, 0, 0, k, 0, 0)
    }
  }
  // the numbers under a duelist's name at the playhead
  function updateDuelLive(c, tel) {
    const who = c.side.who
    const sp = telAt(tel, who, 'sp', live.t),
      tn = telAt(tel, who, 'tn', live.t),
      er = telAt(tel, who, 'er', live.t)
    c.live.sp.textContent = sp == null ? '\u2014' : sp + ' ' + (lab.u_s || 'u/s')
    c.live.tn.textContent = tn == null ? '\u2014' : tn + '\u00B0/s'
    c.live.er.textContent = er == null ? '\u2014' : er + '\u00B0'
  }

  // one polyline of a telemetry series; a gap (null) lifts the pen
  function chartLine(cx, tel, xOf, arr, yf, col) {
    cx.strokeStyle = col
    cx.lineWidth = 2
    cx.lineJoin = 'round'
    cx.beginPath()
    let pen = false
    arr.forEach((v, j) => {
      if (v == null) {
        pen = false
        return
      }
      const tick = d.t0 + (tel.i0 + j) * d.step
      const x = xOf(tick),
        y = yf(v)
      if (!pen) {
        cx.moveTo(x, y)
        pen = true
      } else cx.lineTo(x, y)
    })
    cx.stroke()
  }

  function drawDuelChart(c, z, tel) {
    const who = c.side.who
    const G = dp.gut || 0,
      CH = 124
    const cx = c.cx,
      W2 = c.w,
      H2 = c.h,
      padB = 14,
      hh = CH - padB
    cx.clearRect(0, 0, W2, H2)
    cx.fillStyle = rgba(C.text2, 0.07)
    cx.fillRect(G, 0, W2 - G, hh)
    const xOf = (tick) => G + ((tick - z.a) / Math.max(1, z.b - z.a)) * (W2 - G - 2) + 1
    const ySp = (v) => hh - Math.min(1, v / c.vmax) * (hh - 3) - 1
    const yEr = (v) => hh - Math.min(1, v / ERR_MAX) * (hh - 3) - 1
    chartLine(cx, tel, xOf, tel[who].er, yEr, C.acc)
    chartLine(cx, tel, xOf, tel[who].sp, ySp, C.text)
    // the moving threshold: shots above it are the moving shots
    if (THR != null && THR <= c.vmax) {
      cx.setLineDash([4, 3])
      cx.strokeStyle = rgba(C.text2, 0.8)
      cx.lineWidth = 1
      cx.beginPath()
      cx.moveTo(G, ySp(THR))
      cx.lineTo(W2, ySp(THR))
      cx.stroke()
      cx.setLineDash([])
    }
    // this player's shots (ticks along the bottom), the first shot taller
    if (c.p) {
      const pi = P.indexOf(c.p)
      cx.strokeStyle = C.text
      cx.lineWidth = 2
      for (const sh of d.shots) {
        if (sh[1] !== pi || sh[0] < z.a || sh[0] > z.b) continue
        const x = Math.round(xOf(sh[0])) + 0.5
        cx.beginPath()
        cx.moveTo(x, hh)
        cx.lineTo(x, hh + 7)
        cx.stroke()
      }
    }
    drawLanes(c, z, xOf, CH, G, W2)
    // the first shot, the kill and the playhead cross the chart AND the lanes
    if (c.side.ft != null && c.side.ft >= z.a && c.side.ft <= z.b) {
      const x = Math.round(xOf(c.side.ft)) + 0.5
      cx.strokeStyle = C.good
      cx.lineWidth = 1.5
      cx.beginPath()
      cx.moveTo(x, 0)
      cx.lineTo(x, H2)
      cx.stroke()
    }
    const xk = Math.round(xOf(z.tk)) + 0.5
    cx.strokeStyle = rgba(C.text2, 0.9)
    cx.lineWidth = 1.5
    cx.beginPath()
    cx.moveTo(xk, 0)
    cx.lineTo(xk, H2)
    cx.stroke()
    const xp = xOf(live.t)
    cx.strokeStyle = C.text
    cx.lineWidth = 2
    cx.beginPath()
    cx.moveTo(xp, 0)
    cx.lineTo(xp, H2)
    cx.stroke()
    // axis hints
    cx.font = '11px ' + FF
    cx.fillStyle = C.text2
    cx.textAlign = 'left'
    cx.fillText(Math.round(c.vmax) + ' ' + (lab.u_s || 'u/s'), G + 6, 14)
    cx.textAlign = 'right'
    cx.fillText(ERR_MAX + '\u00B0', W2 - 6, 14)
  }

  function drawDuelPanel() {
    if (!dp) return
    const z = duelAt(dp.sel)
    if (!z) return
    const tel = z.tel || null
    for (const c of dp.cols) {
      updateDuelLive(c, tel)
      if (!c.cx || !tel) continue
      drawDuelChart(c, z, tel)
    }
  }
  // the held-key runs of one duelist: movement and body keys in the side colour,
  // the mouse in the text colour; a label lights up while its key is held
  function drawLanes(c, z, xOf, top, G, W2) {
    const lanes = dp.lanes
    const kb = c.p && c.p.kb
    if (!lanes.length) return
    const cx = c.cx
    const j0 = Math.max(0, sampleIdx(z.a)),
      j1 = sampleIdx(z.b),
      jNow = sampleIdx(live.t)
    const sideC = sideCol(c.p ? c.p.side : '?')
    const now = kb ? kb[jNow] || 0 : 0
    cx.font = '600 11px ' + FF
    cx.textAlign = 'right'
    cx.textBaseline = 'middle'
    for (const ln of lanes) {
      const y = top + ln.y,
        bh = LANE_H - 4
      cx.fillStyle = rgba(C.text2, 0.06)
      cx.fillRect(G, y, W2 - G, bh)
      const held = ((now >> ln.bit) & 1) === 1
      cx.fillStyle = held ? C.text : rgba(C.text2, 0.85)
      cx.fillText(ln.label, G - 8, y + bh / 2 + 0.5)
      if (!kb) continue
      cx.fillStyle = ln.g === 2 ? rgba(C.text, 0.85) : sideC
      let run = -1
      for (let j = j0; j <= j1 + 1; j++) {
        const on = j <= j1 && j < kb.length && ((kb[j] >> ln.bit) & 1) === 1
        if (on && run < 0) run = j
        if (!on && run >= 0) {
          const xa = xOf(d.t0 + run * d.step),
            xb = xOf(d.t0 + j * d.step)
          cx.fillRect(xa, y, Math.max(2, xb - xa), bh)
          run = -1
        }
      }
    }
    cx.textBaseline = 'alphabetic'
  }

  return { buildDuelPanel, drawDuelPanel, sizeCharts }
}
