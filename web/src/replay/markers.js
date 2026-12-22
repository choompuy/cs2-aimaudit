// Tracers, impacts and the player markers with their name plates.
import { rgba } from './helpers.js'
import { PLATE_H, roundRect, runAt, valAt, weaponAt } from './constants.js'

// `live` reads the player state that changes while it runs: H, hov, sel, t
export function createMarkers({
  BOMB_WHITE,
  C,
  FF,
  IC,
  INK,
  P,
  S,
  blindAt,
  ctx,
  d,
  drawIcon,
  duelAt,
  halo,
  iconH,
  panels,
  sideCol,
  state,
  toPx,
  visible,
  live,
}) {
  function drawTracers() {
    const fade = 0.22 * d.tr
    for (const sh of d.shots) {
      const tk = sh[0],
        p = sh[1] >= 0 ? P[sh[1]] : null
      if (!visible(p) || tk > live.t || live.t - tk > fade) continue
      const s = state(p, tk)
      if (!s || s.x == null) continue
      const a = ((s.yaw == null ? 0 : s.yaw) * Math.PI) / 180
      const a0 = toPx(s.lvl, s.x, s.y)
      const b0 = toPx(s.lvl, s.x + Math.cos(a) * 700, s.y + Math.sin(a) * 700)
      ctx.globalAlpha = 0.7 * (1 - (live.t - tk) / fade)
      ctx.strokeStyle = sideCol(p.side)
      ctx.lineWidth = 1.5
      ctx.beginPath()
      ctx.moveTo(a0[0], a0[1])
      ctx.lineTo(b0[0], b0[1])
      ctx.stroke()
    }
    ctx.globalAlpha = 1
  }

  // A marker, from the outside in: the cone he looks at, the HP ring (the team
  // colour up to hp%, red under 30), the disc in the team colour with a nose.
  // The name is above it, the weapon (white, with a halo) under it; names never
  // overlap: a plate that would hit another one moves up.
  function drawMarker(s, px, py, R, col, bl) {
    const a = (-(s.yaw == null ? 0 : s.yaw) * Math.PI) / 180
    // the view cone: a blinded player sees nothing, it comes back as he does
    const far = R * 4.6,
      seen = bl ? 1 - bl.k : 1
    if (seen > 0.02) {
      const g = ctx.createRadialGradient(px, py, R, px, py, far)
      g.addColorStop(0, rgba(col, 0.42 * seen))
      g.addColorStop(1, rgba(col, 0))
      ctx.fillStyle = g
      ctx.beginPath()
      ctx.moveTo(px, py)
      ctx.arc(px, py, far, a - 0.42, a + 0.42)
      ctx.closePath()
      ctx.fill()
    }
    // the dark base under everything (keeps the marker off the art)
    ctx.fillStyle = rgba(C.bg, 0.7)
    ctx.beginPath()
    ctx.arc(px, py, R + 0.5, 0, Math.PI * 2)
    ctx.fill()
    const nx = Math.cos(a),
      ny = Math.sin(a),
      tipR = R + 5,
      base = R - 0.5,
      hw = R * 0.5
    ctx.fillStyle = col
    ctx.beginPath()
    ctx.moveTo(px + nx * tipR, py + ny * tipR)
    ctx.lineTo(px + nx * base - ny * hw, py + ny * base + nx * hw)
    ctx.lineTo(px + nx * base + ny * hw, py + ny * base - nx * hw)
    ctx.closePath()
    ctx.fill()
    ctx.beginPath()
    ctx.arc(px, py, R - 3, 0, Math.PI * 2)
    ctx.fill()
    // the HP ring
    const hp = s.hp == null ? 100 : Math.max(0, Math.min(100, s.hp))
    ctx.lineWidth = 2
    ctx.strokeStyle = rgba(col, 0.2)
    ctx.beginPath()
    ctx.arc(px, py, R - 1, 0, Math.PI * 2)
    ctx.stroke()
    if (hp > 0) {
      ctx.strokeStyle = hp < 30 ? C.bad : col
      ctx.beginPath()
      ctx.arc(px, py, R - 1, -Math.PI / 2, -Math.PI / 2 + (Math.PI * 2 * hp) / 100)
      ctx.stroke()
    }
    if (bl) drawBlind(px, py, R, bl)
  }
  // Blinded: the disc is white and gets its colour back as the eyes do, an arc
  // around it runs out like a clock.
  function drawBlind(px, py, R, bl) {
    ctx.fillStyle = rgba(C.flash, 0.15 + 0.8 * bl.k)
    ctx.beginPath()
    ctx.arc(px, py, R - 2, 0, Math.PI * 2)
    ctx.fill()
    ctx.lineWidth = 2
    ctx.strokeStyle = rgba(C.flash, 0.9)
    ctx.beginPath()
    ctx.arc(px, py, R + 2.5, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * bl.k)
    ctx.stroke()
  }

  // the visible players with their screen position, size and state
  function playerDrawables(z) {
    const R0 = Math.max(6.5, Math.min(8, live.H / 85))
    const ord = []
    P.forEach((p, pi) => {
      if (!visible(p)) return
      const s = state(p, live.t)
      if (!s || s.x == null || s.y == null) return
      const q = toPx(s.lvl, s.x, s.y)
      const pn = panels[s.lvl] || panels[0]
      // the markers grow with the zoom, much slower than the map
      const k = pn ? Math.max(0.9, Math.min(1.5, Math.pow(pn.v.z, 0.3))) : 1
      const hot = pi === live.hov || (!!z && (z.ki === pi || z.vi === pi))
      ord.push({ p: p, pi: pi, s: s, px: q[0], py: q[1], R: R0 * k, hot: hot, bl: s.al ? blindAt(pi, live.t) : null, w: '' })
    })
    return ord
  }

  function sortDrawables(ord) {
    // z-order on the map: the dead sink to the bottom (the earlier the death,
    // the lower they lie); the living keep the LEFT TABLE's order - the top
    // row of the list paints last, on top
    ord.sort((A, B) => {
      const ad = !A.s.al,
        bd = !B.s.al
      if (ad !== bd) return ad ? -1 : 1
      if (ad) return deathTick[A.pi] - deathTick[B.pi]
      return B.pi - A.pi
    })
  }

  // the first pass: every marker (a dead one as the skull / cross), the rings
  function drawMarkers(ord) {
    for (const it of ord) {
      const s = it.s,
        px = it.px,
        py = it.py,
        R = it.R,
        col = sideCol(it.p.side)
      if (s.al) it.w = weaponAt(it.p, live.t)
      marks.push({ x: px, y: py, r: s.al ? R + 5 : 9, pi: it.pi, al: s.al })
      if (!s.al) {
        // the skull of the icon set in a washed-out team colour; the cross
        // stays as the no-icon fallback. The name shows on hover only
        ctx.globalAlpha = it.pi === live.hov ? 1 : 0.6
        if (!drawIcon('skull', px, py, col, 15)) {
          ctx.strokeStyle = col
          ctx.lineWidth = 2
          const r = R * 0.65
          ctx.beginPath()
          ctx.moveTo(px - r, py - r)
          ctx.lineTo(px + r, py + r)
          ctx.moveTo(px + r, py - r)
          ctx.lineTo(px - r, py + r)
          ctx.stroke()
        }
        ctx.globalAlpha = 1
        continue
      }
      drawMarker(s, px, py, R, col, it.bl)
      // the hovered player and the two duelists of the selected duel are ringed
      // (a blinded one has his arc already: never two of them)
      if (it.hot && !it.bl) {
        ctx.beginPath()
        ctx.arc(px, py, R + 2.5, 0, Math.PI * 2)
        ctx.strokeStyle = rgba(INK, 0.8)
        ctx.lineWidth = 1.25
        ctx.stroke()
      }
    }
  }

  // the second pass, over every marker: the weapon and the bomb on one row under it
  function drawMarkerGear(ord) {
    for (const it of ord) {
      const p = it.p,
        s = it.s,
        px = it.px,
        py = it.py,
        R = it.R
      if (!s.al) continue
      const inv = (runAt(p.inv, live.t) || [0, []])[1]
      const wy = py + R + 11,
        ICO_H = it.w ? iconH(it.w, 15, 13) : 13
      const wm = it.w ? IC[it.w] : null
      let bx = px
      if (wm) {
        drawIcon(it.w, px, wy, it.w === 'c4' ? BOMB_WHITE : INK, ICO_H)
        bx = px + (ICO_H * (wm[1] && wm[2] ? wm[1] / wm[2] : 1)) / 2 + 11
      } else if (it.w) {
        ctx.font = '11px ' + FF
        ctx.fillStyle = C.text2
        halo(it.w, px, wy + 4)
        bx = px + R + 14
      }
      if (inv.indexOf('c4') >= 0 && it.w !== 'c4') drawIcon('c4', bx, wy, BOMB_WHITE, 15)
      // right of the marker: defusing, the seconds of blindness left
      let sx = px + R + 13
      if (valAt(p.dg, live.t, 0) === 1 && drawIcon('defuse', sx, py, INK, 14)) sx += 11
      if (it.bl) {
        ctx.font = '700 12px ' + FF
        ctx.fillStyle = C.flash
        ctx.textAlign = 'left'
        halo(it.bl.left.toFixed(1), sx - 5, py + 4)
        ctx.textAlign = 'center'
      }
    }
  }

  // the names last, over everything
  function drawNamePlates(ord) {
    // their places do not depend on what is hovered: the living first, a dead
    // one's name (hover only) gives way
    const taken = []
    for (let i = ord.length - 1; i >= 0; i--) {
      const it = ord[i],
        p = it.p,
        s = it.s,
        px = it.px,
        py = it.py,
        R = it.R
      if (!s.al && it.pi !== live.hov) continue
      if (S.labels || it.hot) {
        ctx.font = '600 12px ' + FF
        const nm = plateText(p.name)
        const w = Math.ceil(ctx.measureText(nm).width) + 12
        const y0 = py - R - 8 - PLATE_H
        let y = y0
        for (let n = 0; n < 12; n++) {
          const hit = taken.find((b) => Math.abs(b.x - px) < (b.w + w) / 2 + 2 && Math.abs(b.y - y) < PLATE_H + 2)
          if (!hit) break
          y = hit.y - PLATE_H - 2
        }
        taken.push({ x: px, y: y, w: w })
        // moved away from its marker: a thin leader line
        if (y < y0 - 1) {
          ctx.strokeStyle = rgba(sideCol(p.side), 0.6)
          ctx.lineWidth = 1
          ctx.beginPath()
          ctx.moveTo(px, y + PLATE_H)
          ctx.lineTo(px, py - R - 3)
          ctx.stroke()
        }
        ctx.fillStyle = rgba(C.bg, it.hot ? 0.92 : 0.72)
        roundRect(ctx, px - w / 2, y, w, PLATE_H, 4)
        ctx.fill()
        ctx.fillStyle = it.hot ? INK : sideCol(p.side)
        ctx.fillText(nm, px, y + 12.5)
      }
    }
  }

  function drawPlayers() {
    ctx.textAlign = 'center'
    marks = []
    const ord = playerDrawables(duelAt(live.sel))
    sortDrawables(ord)
    drawMarkers(ord)
    drawMarkerGear(ord)
    drawNamePlates(ord)
  }
  // the markers of the current frame, for the hover (hoverAt)
  let marks = []
  // a name plate is at most PLATE_W wide: a longer name (in the plate's font,
  // set by the caller) is cut with an ellipsis; per name, measured once
  const PLATE_W = 130,
    plateCut = new Map()
  if (document.fonts) document.fonts.ready.then(() => plateCut.clear()) // measured in a fallback font
  function plateText(s) {
    let r = plateCut.get(s)
    if (r != null) return r
    r = s
    if (ctx.measureText(s).width > PLATE_W) {
      const cs = Array.from(s)
      while (cs.length > 1 && ctx.measureText(cs.join('') + '…').width > PLATE_W) cs.pop()
      r = cs.join('').trimEnd() + '…'
    }
    plateCut.set(s, r)
    return r
  }
  // the first tick each player dies (Infinity = alive the whole round,
  // -Infinity = dead from the start): the stacking order of the corpses
  const deathTick = P.map((p) => {
    const al = p.al
    if (!al || !al.length) return Infinity
    for (let i = 1; i < al.length; i++) if (al[i - 1] && !al[i]) return d.t0 + i * d.step
    return al[0] ? Infinity : -Infinity
  })
  // the hits that did not kill: the one that did is the cross of the kill
  const wounds = d.hits.filter((h) => !d.kills.some((k) => k[2] === h[2] && Math.abs(k[0] - h[0]) <= 2))
  function drawImpacts() {
    const fadeHit = 0.45 * d.tr,
      fadeKill = 1.2 * d.tr
    for (const h of wounds) {
      const tk = h[0],
        v = h[2] >= 0 ? P[h[2]] : null
      if (!visible(v) || tk > live.t || live.t - tk > fadeHit) continue
      const s = state(v, tk)
      if (!s || s.x == null) continue
      const q = toPx(s.lvl, s.x, s.y),
        px = q[0],
        py = q[1]
      const k = 1 - (live.t - tk) / fadeHit,
        r = 9 + 7 * k
      ctx.globalAlpha = 0.85 * k
      ctx.strokeStyle = C.hit
      ctx.lineWidth = 1.5
      ctx.beginPath() // 4-point star
      ctx.moveTo(px, py - r)
      ctx.lineTo(px + r * 0.35, py - r * 0.35)
      ctx.lineTo(px + r, py)
      ctx.lineTo(px + r * 0.35, py + r * 0.35)
      ctx.lineTo(px, py + r)
      ctx.lineTo(px - r * 0.35, py + r * 0.35)
      ctx.lineTo(px - r, py)
      ctx.lineTo(px - r * 0.35, py - r * 0.35)
      ctx.closePath()
      ctx.stroke()
    }
    for (const k of d.kills) {
      const tk = k[0],
        v = k[2] >= 0 ? P[k[2]] : null
      if (!visible(v) || tk > live.t || live.t - tk > fadeKill) continue
      const s = state(v, tk)
      if (!s || s.x == null) continue
      const q = toPx(s.lvl, s.x, s.y),
        px = q[0],
        py = q[1]
      ctx.globalAlpha = 1 - (live.t - tk) / fadeKill
      ctx.strokeStyle = C.dead
      ctx.lineWidth = 2.5
      const r = 10
      ctx.beginPath()
      ctx.moveTo(px - r, py - r)
      ctx.lineTo(px + r, py + r)
      ctx.moveTo(px + r, py - r)
      ctx.lineTo(px - r, py + r)
      ctx.stroke()
    }
    ctx.globalAlpha = 1
  }

  return {
    drawImpacts,
    drawPlayers,
    drawTracers,
    get marks() {
      return marks
    },
  }
}
