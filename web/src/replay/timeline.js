// The timeline under the map, its bomb and round marks and the rounds row.
import { el } from './helpers.js'
import { BOMB_GLYPH, BOMB_ICON, WHY_GLYPH, WHY_ICON, fmtT, sideCls } from './constants.js'

// `live` reads the player state that changes while it runs: W, playing, scrubbing, t
export function createTimeline({
  IC,
  P,
  T0,
  clampT,
  d,
  draw,
  endWhy,
  iconEl,
  lab,
  playBtn,
  roundsEl,
  setPlaying,
  setTriggerValue,
  stepSpeed,
  tl,
  toggleFull,
  winEnd,
  winStart,
  live,
}) {
  // ---------- timeline ---------------------------------------------------------------------
  const span = Math.max(1, d.t1 - d.t0)
  const pct = (tick) => (tick - d.t0) / span
  const sideOf = (i) => (i >= 0 && P[i] ? P[i].side : '?')
  // ONE row above the track: the round clock and, over it, the bomb plant /
  // defuse / explosion and the end of the round
  const bm = el('div', 'rr-bm'),
    bmAt = [],
    clock = []
  const addBm = (tick, glyph, title, iconKey) => {
    if (tick == null || tick < d.t0 || tick > d.t1) return
    // the end of the round on its defuse / explosion: one icon, both titles
    const same = [...bm.children].find((e) => e.dataset.k === iconKey && Math.abs(+e.dataset.at - pct(tick)) < 0.01)
    if (same) {
      same.title += ' · ' + title
      return
    }
    const m = el('span', 'rr-bmk')
    m.dataset.k = iconKey || ''
    m.dataset.at = pct(tick)
    const ic = iconKey ? iconEl(iconKey, title, 14) : null
    if (ic) m.appendChild(ic)
    else if (glyph) m.textContent = glyph
    else return
    m.style.left = pct(tick) * 100 + '%'
    bmAt.push(pct(tick))
    m.title = title
    m.addEventListener('click', () => {
      if (live.playing) setPlaying(false)
      seek(tick)
    })
    bm.appendChild(m)
  }
  for (const b of d.bomb || []) {
    if (!BOMB_GLYPH[b[1]]) continue
    const who = b[1] !== 'boom' && b[2] >= 0 && P[b[2]] ? ' \u00B7 ' + P[b[2]].name : ''
    addBm(b[0], BOMB_GLYPH[b[1]], (lab['b_' + b[1]] || b[1]) + ' ' + fmtT((b[0] - T0) / d.tr) + who, BOMB_ICON[b[1]])
  }
  if (d.out && d.out.end != null && d.out.win) {
    const ewhy = endWhy(d.out.why)
    addBm(
      d.out.end,
      WHY_GLYPH[d.out.why] || WHY_GLYPH[ewhy] || '\u2691',
      (d.out.win === 'CT' ? lab.won_ct || 'CT' : lab.won_t || 'T') + ' \u00B7 ' + (lab['why_' + ewhy] || ewhy),
      WHY_ICON[ewhy],
    )
  }
  const track = el('div', 'rr-track')
  track.tabIndex = 0
  track.setAttribute('role', 'slider')
  track.setAttribute('aria-label', lab.time || 'time')
  // a clock label every 10 / 15 / 30 s
  {
    const secs = (d.t1 - T0) / d.tr
    const every = secs <= 60 ? 10 : secs <= 120 ? 15 : 30
    for (let s = 0; s <= secs; s += every) {
      const at = pct(T0 + s * d.tr)
      // the labels at the ends stay inside the track
      const a = el('span', 'rr-tm' + (at < 0.02 ? ' first' : at > 0.98 ? ' last' : ''), fmtT(s))
      a.style.left = at * 100 + '%'
      bm.insertBefore(a, bm.firstChild)
      clock.push([a, at])
    }
  }
  // a label gives way to an event it would run into
  const clearClock = () => {
    const w = tl.clientWidth || live.W
    for (const [a, at] of clock) a.hidden = bmAt.some((b) => Math.abs(b - at) * w < 28)
  }
  tl.append(bm, track)
  const fill = el('div', 'rr-fill')
  track.appendChild(fill)
  const killTitle = (k) => {
    const a = k[1] >= 0 ? P[k[1]] : null,
      v = k[2] >= 0 ? P[k[2]] : null
    let s = (a ? a.name : '?') + ' > ' + (v ? v.name : '?')
    if (k[3]) s += ' [' + k[3] + ']'
    if (k[4]) s += ' \u00B7 ' + (lab.hs || 'HS')
    return s
  }
  for (const k of d.kills) {
    const m = el('div', 'rr-mark ' + sideCls(sideOf(k[1])))
    m.style.left = pct(k[0]) * 100 + '%'
    m.title = killTitle(k)
    track.appendChild(m)
  }
  const segs = d.duels.map((z) => {
    const s = el('div', 'rr-seg')
    s.style.left = pct(z.a) * 100 + '%'
    s.style.width = Math.max(0.5, (pct(z.b) - pct(z.a)) * 100) + '%'
    track.appendChild(s)
    return s
  })
  const dimA = el('div', 'rr-dim'),
    dimB = el('div', 'rr-dim')
  const ph = el('div', 'rr-ph')
  track.append(dimA, dimB, ph)

  const tickAt = (ev) => {
    const r = track.getBoundingClientRect()
    const f = Math.max(0, Math.min(1, (ev.clientX - r.left) / Math.max(1, r.width)))
    return Math.round(d.t0 + f * span)
  }
  track.addEventListener('pointerdown', (e) => {
    e.preventDefault()
    try {
      track.setPointerCapture(e.pointerId)
    } catch (err) {
      /* ignore */
    }
    live.scrubbing = true
    if (live.playing) setPlaying(false)
    seek(tickAt(e))
  })
  track.addEventListener('pointermove', (e) => {
    if (live.scrubbing) seek(tickAt(e))
  })
  track.addEventListener('pointerup', () => {
    live.scrubbing = false
  })
  track.addEventListener('pointercancel', () => {
    live.scrubbing = false
  })
  // keys on the focused timeline: <- / -> = ONE sample (a few ticks, for
  // frame-by-frame aim study), Shift = 1 s, Home / End, Space = play, [ ] = speed
  track.addEventListener('keydown', (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return
    const k = e.code === 'BracketLeft' ? '[' : e.code === 'BracketRight' ? ']' : e.key
    if (e.code === 'KeyF' || k === 'f') {
      e.preventDefault()
      toggleFull()
      return
    }
    if (k === ' ' || k === 'Spacebar') {
      e.preventDefault()
      playBtn.click()
      return
    }
    if (k === '[' || k === ']') {
      e.preventDefault()
      stepSpeed(k === '[' ? -1 : 1)
      return
    }
    if (k !== 'ArrowLeft' && k !== 'ArrowRight' && k !== 'Home' && k !== 'End') return
    e.preventDefault()
    if (live.playing) setPlaying(false)
    const st = e.shiftKey ? d.tr : d.step
    if (k === 'Home') seek(winStart())
    else if (k === 'End') seek(winEnd())
    else seek(live.t + (k === 'ArrowLeft' ? -st : st))
  })
  function seek(x) {
    live.t = clampT(x)
    draw()
  }

  // ---------- rounds row (below the timeline): winner colour + how it ended ------------------
  function buildRounds() {
    roundsEl.replaceChildren()
    if (lab.rounds) roundsEl.setAttribute('aria-label', lab.rounds)
    for (const [n, w, why0] of d.rounds) {
      // the CURRENT round may carry no recorded reason: endWhy() reads it
      // off this round's bomb story instead of leaving a bare flag
      const why = w ? (WHY_ICON[why0] || WHY_GLYPH[why0] ? why0 : n === d.round ? endWhy(why0) : 'elim') : why0
      const b = el('button', 'rr-rd' + (w === 'CT' ? ' wct' : w === 'T' ? ' wt' : '') + (n === d.round ? ' cur' : ''))
      b.type = 'button'
      b.appendChild(document.createTextNode(String(n)))
      // the end-reason slot under the number: the icon, the glyph fallback,
      // or an empty holder so undecided rounds keep the same chip height
      const slot = el('span', 'rr-rgslot')
      if (why && WHY_GLYPH[why]) {
        slot.appendChild(WHY_ICON[why] && IC[WHY_ICON[why]] ? iconEl(WHY_ICON[why], lab['why_' + why] || why, 14) : el('i', 'rr-rg', WHY_GLYPH[why]))
      }
      b.appendChild(slot)
      let tip = (lab.round || 'R') + ' ' + n
      if (w === 'CT') tip += ' \u00B7 ' + (lab.won_ct || '')
      else if (w === 'T') tip += ' \u00B7 ' + (lab.won_t || '')
      if (why) tip += ' \u00B7 ' + (lab['why_' + why] || '')
      b.title = tip
      b.setAttribute('aria-label', tip)
      b.addEventListener('click', () => {
        if (n !== d.round) setTriggerValue('rnd', n)
      })
      roundsEl.appendChild(b)
    }
    const cur = roundsEl.querySelector('.rr-rd.cur')
    if (cur) {
      roundsEl.scrollLeft = Math.max(0, cur.offsetLeft - (roundsEl.clientWidth - cur.offsetWidth) / 2)
    }
  }

  return { buildRounds, clearClock, dimA, dimB, fill, pct, ph, seek, segs, sideOf, track }
}
