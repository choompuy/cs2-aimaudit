// Grenades on the map: flights and what they do where they land.
import { NADE_IC, NADE_R, NADE_TRAIL_S, nadeIconH } from './constants.js'

// `live` reads the player state that changes while it runs: t
export function createNades({ C, IC, P, ctx, d, drawIcon, sideCol, sideOf, toPx, visible, live }) {
  const ND = d.nades || { fly: [], fx: [] }
  const nadeCol = (pi) => sideCol(sideOf(pi))
  const nadeIcon = (kind, pi) => {
    if (kind === 'fire' || kind === 'molotov') return sideOf(pi) === 'CT' && IC.incgrenade ? 'incgrenade' : 'molotov'
    return NADE_IC[kind]
  }
  // a grenade of a hidden player (the eye) is hidden with him
  const nadeShown = (pi) => pi < 0 || visible(P[pi])
  const pxLen = (lvl, x, y, r) => Math.abs(toPx(lvl, x + r, y)[0] - toPx(lvl, x, y)[0])
  const disc = (q, r) => {
    ctx.beginPath()
    ctx.arc(q[0], q[1], Math.max(1, r), 0, 2 * Math.PI)
  }
  function nadeMark(kind, pi, q, h, col) {
    // the icon, or a dot when the icon set is missing
    if (drawIcon(nadeIcon(kind, pi), q[0], q[1], col, h)) return
    const a = ctx.globalAlpha
    disc(q, 3.5)
    ctx.fillStyle = col
    ctx.fill()
    ctx.strokeStyle = C.bg
    ctx.lineWidth = 1.5
    ctx.globalAlpha = a
    ctx.stroke()
  }
  function drawNadeFx() {
    for (const f of ND.fx) {
      const kind = f[0],
        pi = f[1],
        a = f[2],
        b = f[3]
      if (live.t < a || live.t > b || !nadeShown(pi)) continue
      const q = toPx(f[6], f[4], f[5])
      const R = pxLen(f[6], f[4], f[5], NADE_R[kind] || 60)
      const col = nadeCol(pi)
      const age = (live.t - a) / d.tr,
        left = (b - live.t) / d.tr
      ctx.lineWidth = 1.5
      let k = 1
      if (kind === 'smoke' || kind === 'fire') {
        // blooms, holds, thins out at the end
        k = Math.max(0, Math.min(1, age / (kind === 'smoke' ? 0.8 : 0.4), left / 1.2))
        disc(q, R)
        ctx.fillStyle = col
        ctx.globalAlpha = (kind === 'smoke' ? 0.3 : 0.24) * k
        ctx.fill()
        ctx.strokeStyle = col
        ctx.globalAlpha = 0.9 * k
        if (kind === 'fire') {
          ctx.lineWidth = 2
          ctx.setLineDash([5, 3])
        }
        ctx.stroke()
        ctx.setLineDash([])
        ctx.globalAlpha = k
        nadeMark(kind, pi, q, nadeIconH(R), col)
      } else if (kind === 'decoy') {
        disc(q, R * (1 + 0.25 * Math.sin(age * 9)))
        ctx.strokeStyle = col
        ctx.globalAlpha = 0.8
        ctx.stroke()
        ctx.globalAlpha = 1
        nadeMark(kind, pi, q, 13, col)
      } else {
        // flash / HE: a ring going out and fading, the icon where it went off
        k = (live.t - a) / Math.max(1, b - a)
        disc(q, R * (0.25 + 0.75 * k))
        if (kind === 'flash') {
          ctx.fillStyle = col
          ctx.globalAlpha = 0.3 * (1 - k)
          ctx.fill()
        }
        ctx.strokeStyle = col
        ctx.lineWidth = 2.5
        ctx.globalAlpha = 1 - k
        ctx.stroke()
        ctx.globalAlpha = Math.min(1, 2 * (1 - k))
        nadeMark(kind, pi, q, 18, col)
      }
    }
    ctx.globalAlpha = 1
  }
  function drawNadeFlights() {
    for (const f of ND.fly) {
      const kind = f[0],
        pi = f[1],
        ts = f[2],
        xs = f[3],
        ys = f[4],
        lv = f[5],
        n = ts.length
      if (n < 2 || live.t < ts[0] || live.t > ts[n - 1] || !nadeShown(pi)) continue
      let i = 0
      while (i < n - 2 && ts[i + 1] <= live.t) i++
      const u = Math.min(1, (live.t - ts[i]) / Math.max(1, ts[i + 1] - ts[i]))
      const lvl = (j) => (Array.isArray(lv) ? lv[j] : lv) || 0
      const col = nadeCol(pi)
      const now = toPx(lvl(i), xs[i] + (xs[i + 1] - xs[i]) * u, ys[i] + (ys[i + 1] - ys[i]) * u)
      const from = live.t - NADE_TRAIL_S * d.tr
      ctx.beginPath()
      let on = false
      for (let j = 0; j <= i; j++) {
        if (ts[j] < from) continue
        const q = toPx(lvl(j), xs[j], ys[j])
        if (on) ctx.lineTo(q[0], q[1])
        else ctx.moveTo(q[0], q[1])
        on = true
      }
      if (on) {
        ctx.lineTo(now[0], now[1])
        ctx.strokeStyle = col
        ctx.lineWidth = 1.5
        ctx.globalAlpha = 0.6
        ctx.stroke()
      }
      ctx.globalAlpha = 1
      nadeMark(kind, pi, now, 15, col)
    }
  }

  return { disc, drawNadeFlights, drawNadeFx, pxLen }
}
