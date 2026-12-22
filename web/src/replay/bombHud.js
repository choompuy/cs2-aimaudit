// The clock HUD (freeze, plant, bomb, defuse) and the bomb on the map.
import { C4_S, PLANT_S, fmtT, secTxt, valAt, weaponAt } from './constants.js'
import { el } from './helpers.js'

// `live` reads the player state that changes while it runs: t
export function createBombHud({ C, P, T0, ctx, d, disc, drawIcon, iconEl, lab, pxLen, sideCol, state, toPx, wrap, live }) {
  const RT = typeof d.rt === 'number' && d.rt > 0 ? d.rt : null
  const bev = (kind) => (d.bomb || []).filter((b) => b[1] === kind)
  const plantT = bev('plant').length ? bev('plant')[0][0] : null
  const planter = plantT != null ? bev('plant')[0][2] : -1
  const boomT = bev('boom').length ? bev('boom')[0][0] : null
  const defT = bev('defuse').length ? bev('defuse')[0][0] : null
  // the explosion: when it happened, else when it would have
  const blowT = boomT != null ? boomT : plantT != null ? plantT + C4_S * d.tr : null
  const defStarts = bev('defuse_start')
  const plantStarts = bev('plant_start')
  const hud = el('div', 'rr-hud')
  const hudMain = el('div', 'rr-hud-m')
  const hudIco = el('span', 'rr-hud-i')
  const hudT = el('b', 'rr-hud-t')
  const hudSub = el('span', 'rr-hud-s')
  hudMain.append(hudIco, hudT, hudSub)
  const hudBar = el('div', 'rr-hud-bar')
  const hudFill = el('i')
  hudBar.appendChild(hudFill)
  // one row under the clock: who plants / defuses, his icon, his time left
  const hudDef = el('div', 'rr-hud-d')
  const hudDefIco = el('span', 'rr-hud-i')
  const hudDefTxt = el('span', 'rr-hud-dn')
  const hudDefT = el('b', 'rr-hud-t')
  const hudDefBar = el('div', 'rr-hud-bar')
  const hudDefFill = el('i')
  hudDefBar.appendChild(hudDefFill)
  hudDef.append(hudDefIco, hudDefTxt, hudDefT, hudDefBar)
  hud.append(hudMain, hudBar, hudDef)
  wrap.appendChild(hud)
  let hudIcoKey = null,
    hudDefIcoKey = null
  const setIco = (slot, key, cur, color) => {
    if (key === cur) {
      if (slot.firstChild) slot.firstChild.style.setProperty('--icol', color)
      return key
    }
    slot.replaceChildren()
    const ic = key ? iconEl(key, null, 16, color) : null
    if (ic) slot.appendChild(ic)
    slot.hidden = !ic
    return key
  }
  // the defuse going on at t: [start tick, player index, seconds it takes] or null
  function defuseAt() {
    for (let i = defStarts.length - 1; i >= 0; i--) {
      const a = defStarts[i][0],
        pi = defStarts[i][2] // [tick, kind, player]
      if (a > live.t) continue
      const p = pi >= 0 ? P[pi] : null
      const need = p && valAt(p.kit, a, 0) === 1 ? 5 : 10
      if (defT != null && live.t >= defT) return null
      // still on it: the defusing flag when the demo has it, else the time it takes
      const on = p && p.dg ? valAt(p.dg, live.t, 0) === 1 : (live.t - a) / d.tr <= need
      return on && (live.t - a) / d.tr <= need + 0.5 ? [a, pi, need] : null
    }
    return null
  }
  // the plant going on at t: [start tick, player index, seconds it takes] or null.
  // One that ended in the plant takes as long as it did; one given up ends when
  // he dies or puts the bomb away
  function plantingAt() {
    if (plantT != null && live.t >= plantT) return null
    for (let i = plantStarts.length - 1; i >= 0; i--) {
      const a = plantStarts[i][0],
        pi = plantStarts[i][2]
      if (a > live.t) continue
      const done = plantT != null && plantT >= a && (plantT - a) / d.tr <= 6
      const need = done ? (plantT - a) / d.tr : PLANT_S
      if ((live.t - a) / d.tr > need) return null
      const p = pi >= 0 ? P[pi] : null
      if (p && !done) {
        const s = state(p, live.t)
        if ((s && !s.al) || (p.w && p.w.length && weaponAt(p, live.t) !== 'c4')) return null
      }
      return [a, pi, need]
    }
    return null
  }
  function updateHud() {
    const ended = d.out && d.out.end != null && live.t >= d.out.end
    let key = null,
      txt = '',
      sub = '',
      col = '',
      frac = -1,
      barCol = ''
    if (defT != null && live.t >= defT) {
      // defused: how much time the bomb had left
      key = 'defuse'
      txt = blowT != null ? secTxt((blowT - defT) / d.tr) : ''
      col = C.ct
    } else if (boomT != null && live.t >= boomT) {
      key = 'bomb_explode'
      txt = ''
      col = C.bad
    } else if (plantT != null && live.t >= plantT && blowT != null) {
      const left = (blowT - live.t) / d.tr
      key = 'bomb'
      txt = secTxt(left)
      col = C.bad
      frac = left / Math.max(1, (blowT - plantT) / d.tr)
      barCol = C.bad
    } else if (live.t < (d.start != null ? d.start : T0)) {
      txt = fmtT(((d.start != null ? d.start : T0) - live.t) / d.tr + 0.999)
      col = C.text2
    } else if (RT) {
      const left = RT - (Math.min(live.t, ended ? d.out.end : live.t) - T0) / d.tr
      txt = fmtT(Math.max(0, left) + 0.999)
      col = left <= 10 ? C.bad : ''
    } else {
      txt = fmtT((live.t - T0) / d.tr)
    }
    if (ended && d.out.win) sub = d.out.win === 'CT' ? lab.won_ct || 'CT' : lab.won_t || 'T'
    hudIcoKey = setIco(hudIco, key, hudIcoKey, col || C.text)
    hudT.textContent = txt
    hudT.hidden = !txt
    hudT.style.color = col || ''
    hudSub.textContent = sub
    hudSub.hidden = !sub
    hudSub.style.color = ended && d.out.win ? sideCol(d.out.win) : ''
    hudBar.hidden = frac < 0
    if (frac >= 0) {
      hudFill.style.width = Math.max(0, Math.min(1, frac)) * 100 + '%'
      hudFill.style.background = barCol
    }
    // under the clock: a plant before the bomb is down, a defuse between the plant
    // and the explosion (never after it)
    const pl = plantingAt()
    const df = !pl && plantT != null && live.t >= plantT && (blowT == null || live.t < blowT) ? defuseAt() : null
    const row = pl || df
    hudDef.hidden = !row
    hudDef.classList.toggle('pl', !!pl)
    if (row) {
      const [a, pi, need] = row
      const left = need - (live.t - a) / d.tr
      const late = !!df && blowT != null && a + need * d.tr > blowT
      const rc = pl ? C.t : late ? C.bad : C.ct
      // planting: the bomb; defusing: the kit when he has one (none: 10 s)
      hudDefIcoKey = setIco(hudDefIco, pl ? 'c4' : need === 5 ? 'defuse' : null, hudDefIcoKey, rc)
      hudDefTxt.textContent = pi >= 0 && P[pi] ? P[pi].name : '?'
      hudDefT.textContent = secTxt(left)
      hudDefT.style.color = rc
      hudDefFill.style.width = Math.max(0, Math.min(1, left / need)) * 100 + '%'
      hudDefFill.style.background = rc
    }
  }

  // ---------- the bomb on the map: where it was planted, red while it ticks ----------
  let bombAt // {x, y, lvl} of the planter at the plant; null when unknown
  const bombPos = () => {
    if (bombAt !== undefined) return bombAt
    const s = planter >= 0 && P[planter] ? state(P[planter], plantT) : null
    bombAt = s && s.x != null && s.y != null ? s : null
    return bombAt
  }
  function drawBomb() {
    if (plantT == null || live.t < plantT || !bombPos()) return
    const b = bombAt,
      q = toPx(b.lvl, b.x, b.y)
    if (boomT != null && live.t >= boomT) {
      // the blast: a red flash going out, then the mark of it
      const k = Math.min(1, (live.t - boomT) / (1.2 * d.tr))
      if (k < 1) {
        disc(q, pxLen(b.lvl, b.x, b.y, 500) * (0.15 + 0.85 * k))
        ctx.fillStyle = C.bad
        ctx.globalAlpha = 0.35 * (1 - k)
        ctx.fill()
        ctx.strokeStyle = C.bad
        ctx.lineWidth = 2.5
        ctx.globalAlpha = 1 - k
        ctx.stroke()
      }
      ctx.globalAlpha = 0.85
      if (!drawIcon('bomb_explode', q[0], q[1], C.bad, 18)) {
        disc(q, 5)
        ctx.fillStyle = C.bad
        ctx.fill()
      }
      ctx.globalAlpha = 1
      return
    }
    if (defT != null && live.t >= defT) {
      ctx.globalAlpha = 0.85
      if (!drawIcon('bomb', q[0], q[1], C.ct, 16)) {
        disc(q, 5)
        ctx.fillStyle = C.ct
        ctx.fill()
      }
      ctx.globalAlpha = 1
      return
    }
    // ticking: a red ring beats like the bomb does, faster as the time runs out
    const left = blowT != null ? Math.max(0, (blowT - live.t) / d.tr) : C4_S
    const per = left > 20 ? 1 : left > 10 ? 0.5 : left > 5 ? 0.3 : 0.15
    const ph = (((live.t - plantT) / d.tr) % per) / per
    disc(q, 9 + 9 * ph)
    ctx.strokeStyle = C.bad
    ctx.lineWidth = 2
    ctx.globalAlpha = 0.9 * (1 - ph)
    ctx.stroke()
    disc(q, 10)
    ctx.fillStyle = C.bad
    ctx.globalAlpha = 0.22
    ctx.fill()
    ctx.globalAlpha = 1
    if (!drawIcon('bomb', q[0], q[1], C.bad, 16)) {
      disc(q, 5)
      ctx.fillStyle = C.bad
      ctx.fill()
    }
  }

  return { drawBomb, hud, updateHud }
}
