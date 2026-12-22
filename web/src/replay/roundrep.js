// 2D replay front end (mounted by components/ReplayCanvas.tsx). The Python side
// (ui/roundrep.py: round_payload) builds the whole model; this file only
// interpolates, draws and animates. No request happens while playing - the
// one trigger is a click on the rounds bar ("rnd").
//
// Per-browser state that must survive a round switch (the payload is
// replaced, this function runs again) lives on root.__rr: which players are
// hidden from the map, the players panel, the speed and the zoom / pan.
import { btn, el, mixHex, rgba } from './helpers.js'
import {
  fmtT,
  WHY_GLYPH,
  BOMB_GLYPH,
  WHY_ICON,
  BOMB_ICON,
  SPEEDS,
  sideCls,
  spdTxt,
  runAt,
  valAt,
  svg,
  group,
  DPR,
  CMP_W,
  NARROW_W,
  weaponAt,
  ICON_PAD,
  roundRect,
  NADE_IC,
  PLATE_H,
  mark,
} from './constants.js'
import { createPlayerPanel } from './playerPanel.js'
import { createDuelPanel } from './duelPanel.js'
import { createBombHud } from './bombHud.js'
import { createNades } from './nades.js'

export default function (component) {
  const { data, parentElement, setTriggerValue } = component
  const d = data
  const root = parentElement
  const S = root.__rr || (root.__rr = {})
  if (typeof S.cleanup === 'function') {
    try {
      S.cleanup()
    } catch (e) {
      /* ignore */
    }
  }
  S.hidden = S.hidden || {}
  if (S.panel == null) S.panel = true
  if (S.dpanel == null) S.dpanel = true
  if (S.labels == null) S.labels = true
  if (!S.speed) S.speed = 1
  S.view = S.view || []

  const disposers = []
  const cleanup = () => {
    while (disposers.length) {
      try {
        disposers.pop()()
      } catch (e) {
        /* ignore */
      }
    }
  }
  S.cleanup = cleanup

  const lab = d.lab || {}
  const C = d.col || {}
  const P = d.players || []
  // how the round ended, as a reason key: the demo's own when it has a
  // mark, else read it off the bomb story (explosion / defuse) or the wipe -
  // never a bare flag where the fight or the bomb already says what happened
  const endWhy = (why) => {
    if (WHY_GLYPH[why]) return why
    const bs = d.bomb || []
    for (let i = bs.length - 1; i >= 0; i--) {
      if (bs[i][1] === 'boom') return 'bomb'
      if (bs[i][1] === 'defuse') return 'defuse'
    }
    return 'elim'
  }
  const IC = d.icons || {}
  const WLAB = d.wlab || {}
  const wl = (w) => (w ? WLAB[w] || w : '')
  // the tick the round clock counts from: the end of the freeze
  const T0 = typeof d.start === 'number' ? d.start : d.t0
  // One size for things of different proportions. `box` is the height a square
  // icon gets, `cap` the most a line can hold: the longer an icon, the lower
  // it is (a rifle and a pistol weigh about the same), and a knife, a solid
  // shape drawn across its whole image, is smaller still.
  const iconH = (key, box, cap) => {
    const m = IC[key]
    const ar = m && m[1] && m[2] ? m[1] / m[2] : 1
    const knife = /^(knife|bayonet)/.test(key) ? 0.68 : 1
    return Math.round(Math.min(cap || box, box * Math.min(1, Math.pow(ar, -0.25))) * knife)
  }
  const THR = typeof d.thr === 'number' ? d.thr : null
  // the bomb carrier's bomb on the map: white, the yellow one is lost on the radar
  const BOMB_WHITE = C.bomb || C.text
  // the ink of the map: the text colour, a little towards the background (pure
  // white on the dark art is harsh)
  const INK = C.text && C.bg ? mixHex(C.text, C.bg, 0.92) : C.text

  // an icon in the DOM: the SVG is never inlined - only its data URI, as
  // the alpha MASK of a colour box (fill inside the file never matters:
  // grenades, the bomb, the defuse kit and the timer carry no white fill
  // and would stay black otherwise)
  const iconEl = (key, title, h, color) => {
    const m = IC[key]
    if (!m) return null
    const s = el('span', 'rr-ico')
    s.style.setProperty('--ico', 'url("' + m[0] + '")')
    s.style.setProperty('--ar', String(m[1] && m[2] ? m[1] / m[2] : 1))
    if (h) s.style.setProperty('--h', h + 'px')
    if (color) s.style.setProperty('--icol', color)
    if (title) {
      s.title = title
      s.setAttribute('aria-label', title)
      s.setAttribute('role', 'img')
    }
    return s
  }
  const box = el('div', 'rr')
  root.replaceChildren(box)
  // team colours as custom properties for the DOM
  for (const [ck, v] of [
    ['ct', C.ct],
    ['t', C.t],
  ]) {
    if (v) box.style.setProperty('--rr-' + ck, v)
  }
  const FF = (root.isConnected && window.getComputedStyle ? window.getComputedStyle(box).fontFamily : '') || 'system-ui, sans-serif'

  const grid = el('div', 'rr-grid')
  const wrap = el('div', 'rr-wrap')
  const cvs = document.createElement('canvas')
  const left = el('div', 'rr-left')
  const right = el('div', 'rr-right')
  const ctl = el('div', 'rr-ctl')
  const tl = el('div', 'rr-tl')
  const roundsEl = el('div', 'rr-rounds')
  // expand buttons at the top edges to bring back hidden panels
  const ptab = el('button', 'rr-tab rr-tab-l', '\u002B')
  const dtab = el('button', 'rr-tab rr-tab-r', '\u002B')
  ptab.type = 'button'
  dtab.type = 'button'
  ptab.title = lab.players_show || 'show'
  dtab.title = lab.duels_show || 'show'
  ptab.setAttribute('aria-label', ptab.title)
  dtab.setAttribute('aria-label', dtab.title)
  ptab.addEventListener('click', () => {
    S.panel = true
    applyPanel()
    togglePanelButton(left.querySelector('.rr-col-left'), true, true)
    togglePanelButton(ptab, true, true)
    layout()
    draw()
  })
  dtab.addEventListener('click', () => {
    S.dpanel = true
    applyPanel()
    togglePanelButton(right.querySelector('.rr-col-right'), true, false)
    togglePanelButton(dtab, true, false)
    layout()
    draw()
  })
  // the player / duel panels float OVER the map: transparent chrome, the
  // cards keep their own surface
  wrap.append(cvs, left, right, ptab, dtab)
  grid.append(wrap, ctl, tl, roundsEl)
  box.appendChild(grid)
  const duelWrap = el('div', 'rr-duelp hid')
  box.appendChild(duelWrap)

  let playing = false
  let speed = SPEEDS.indexOf(S.speed) >= 0 ? S.speed : 1
  let sel = typeof d.sel === 'number' ? d.sel : -1
  let t = Math.min(Math.max(d.at, d.t0), d.t1)
  let scrubbing = false

  const duelAt = (i) => (i >= 0 && i < d.duels.length ? d.duels[i] : null)
  const winStart = () => {
    const z = duelAt(sel)
    return z ? z.a : d.t0
  }
  const winEnd = () => {
    const z = duelAt(sel)
    return z ? z.b : d.t1
  }
  const clampT = (x) => Math.min(Math.max(x, winStart()), winEnd())
  const sideCol = (side) => (side === 'CT' ? C.ct : side === 'T' ? C.t : C.text2)
  const visible = (p) => !!p && !S.hidden[p.sid]

  // The flash_duration of a demo is the WHOLE length of the blindness, put there at the
  // flash and held (it goes to 0 only after the fade): what is left is counted
  // from the tick it changed. blinds[player] = [[start tick, seconds]]
  const blinds = P.map((p) => {
    const runs = []
    let cur = 0
    ;(p.fl || []).forEach((v, i) => {
      v = v || 0
      if (v === cur) return
      cur = v
      if (v > 0.2) runs.push([d.t0 + i * d.step, v])
    })
    return runs
  })
  // { left: seconds, k: 1 -> 0 } or null
  function blindAt(pi, tick) {
    let r = null
    for (const b of blinds[pi]) {
      if (b[0] <= tick) r = b
      else break
    }
    if (!r) return null
    const left = r[1] - (tick - r[0]) / d.tr
    return left > 0.05 ? { left: left, k: left / r[1] } : null
  }

  const ICO = {
    play: svg('<path d="M6 3l14 9-14 9z"/>', 'currentColor'),
    pause: svg('<rect x="14" y="4" width="4" height="16" rx="1"/><rect x="6" y="4" width="4" height="16" rx="1"/>', 'currentColor'),
    start: svg('<path d="M19 20L9 12l10-8z" fill="currentColor"/><path d="M5 19V5"/>'),
    prev: svg('<path d="m15 18-6-6 6-6"/>'),
    next: svg('<path d="m9 18 6-6-6-6"/>'),
    exit: svg('<path d="M18 6 6 18M6 6l12 12"/>'),
    reset: svg('<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/>'),
    full: svg('<path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/>'),
    unfull: svg('<path d="M8 3v3a2 2 0 0 1-2 2H3M21 8h-3a2 2 0 0 1-2-2V3M3 16h3a2 2 0 0 1 2 2v3M16 21v-3a2 2 0 0 1 2-2h3"/>'),
  }
  const sbtn = (cls, ch, title, fn) => {
    const b = btn('rr-sbtn ' + (cls || ''), ICO[ch] ? null : ch, title, fn)
    if (ICO[ch]) {
      b.classList.add('ic')
      b.innerHTML = ICO[ch]
    }
    return b
  }

  // playback: ONE place owns the rAF loop, so the play button cannot get out
  // of sync with the animation
  let raf = null,
    last = 0
  function loop(ts) {
    raf = null
    const dt = last ? Math.min(0.1, (ts - last) / 1000) : 0
    last = ts
    if (!playing) {
      last = 0
      return
    }
    t = clampT(t + dt * d.tr * speed)
    if (t >= winEnd() - 0.5) {
      t = winEnd()
      setPlaying(false)
    }
    draw()
    if (playing) raf = requestAnimationFrame(loop)
  }
  function setPlaying(on) {
    playing = on
    if (on) {
      if (raf == null) raf = requestAnimationFrame(loop)
    } else {
      if (raf != null) {
        cancelAnimationFrame(raf)
        raf = null
      }
      last = 0
    }
    sync()
  }
  disposers.push(() => {
    playing = false
    if (raf != null) cancelAnimationFrame(raf)
    raf = null
  })

  const roundIdx = () => d.rounds.findIndex((r) => r[0] === d.round)
  const gotoRound = (delta) => {
    const i = roundIdx()
    const nx = d.rounds[i + delta]
    if (i >= 0 && nx) setTriggerValue('rnd', nx[0])
  }

  const playBtn = sbtn('play', 'play', lab.play || 'play', () => {
    if (!playing && t >= winEnd() - 0.5) t = winStart()
    setPlaying(!playing)
  })
  const rPrev = sbtn('', 'prev', lab.round_prev || 'previous round', () => gotoRound(-1))
  const rNext = sbtn('', 'next', lab.round_next || 'next round', () => gotoRound(1))
  const dPrev = sbtn('', 'prev', lab.duel_prev || 'previous duel', () => jumpDuel(-1))
  const dNext = sbtn('', 'next', lab.duel_next || 'next duel', () => jumpDuel(1))
  const exitBtn = sbtn('exit', 'exit', lab.exit || 'exit duel', () => exitDuel())

  // speed: ONE button showing the current speed; a menu with 0.1x..4x opens on
  // hover (mouse) or on click / tap / Enter (touch, keyboard), Escape closes it
  const spdWrap = el('div', 'rr-spd')
  const spdBtn = el('button', 'rr-sbtn spd')
  spdBtn.type = 'button'
  spdBtn.setAttribute('aria-haspopup', 'menu')
  spdBtn.setAttribute('aria-expanded', 'false')
  const spdMenu = el('div', 'rr-spdmenu')
  spdMenu.setAttribute('role', 'menu')
  spdMenu.hidden = true
  const spdItems = SPEEDS.map((s) => {
    const b = el('button', 'rr-spdi', spdTxt(s))
    b.type = 'button'
    b.setAttribute('role', 'menuitemradio')
    b.addEventListener('click', () => {
      setSpeed(s)
      openMenu(false)
      try {
        spdBtn.focus()
      } catch (err) {
        /* ignore */
      }
    })
    spdMenu.appendChild(b)
    return b
  })
  spdWrap.append(spdBtn, spdMenu)
  let menuOpen = false,
    menuPinned = false,
    menuTimer = null
  function openMenu(on, pin) {
    if (menuTimer) {
      clearTimeout(menuTimer)
      menuTimer = null
    }
    menuOpen = on
    menuPinned = on ? !!pin : false
    spdMenu.hidden = !on
    spdBtn.setAttribute('aria-expanded', on ? 'true' : 'false')
  }
  function setSpeed(s) {
    speed = s
    S.speed = s
    sync()
  }
  const stepSpeed = (dir) => {
    const i = SPEEDS.indexOf(speed)
    const j = Math.max(0, Math.min(SPEEDS.length - 1, (i < 0 ? SPEEDS.indexOf(1) : i) + dir))
    setSpeed(SPEEDS[j])
  }
  // a click PINS the menu open (a hover alone closes it when the pointer leaves);
  // a click on the button while it is pinned closes it
  spdBtn.addEventListener('click', () => {
    if (menuOpen && menuPinned) openMenu(false)
    else openMenu(true, true)
  })
  spdWrap.addEventListener('mouseenter', () => {
    if (!menuOpen) openMenu(true, false)
    else if (menuTimer) {
      clearTimeout(menuTimer)
      menuTimer = null
    }
  })
  spdWrap.addEventListener('mouseleave', () => {
    if (menuPinned) return
    if (menuTimer) clearTimeout(menuTimer)
    menuTimer = setTimeout(() => openMenu(false), 250)
  })
  spdWrap.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      openMenu(false)
      spdBtn.focus()
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      openMenu(true, true)
      const root2 = spdWrap.getRootNode()
      const act = root2 && root2.activeElement ? root2.activeElement : document.activeElement
      const k = spdItems.indexOf(act)
      const nx = e.key === 'ArrowDown' ? k + 1 : k - 1
      spdItems[(nx + spdItems.length) % spdItems.length].focus()
    }
  })
  // close on a press OUTSIDE the menu. The player lives in a shadow root, so a
  // listener on the document sees the event retargeted to the shadow HOST:
  // `contains(e.target)` would call every press - on the menu items too -
  // "outside" and close the menu before the click lands. composedPath() holds
  // the real elements.
  const outside = (e) => {
    if (!menuOpen) return
    const path = typeof e.composedPath === 'function' ? e.composedPath() : []
    const inside = path.length ? path.indexOf(spdWrap) >= 0 : spdWrap.contains(e.target)
    if (!inside) openMenu(false)
  }
  document.addEventListener('pointerdown', outside, true)
  disposers.push(() => {
    document.removeEventListener('pointerdown', outside, true)
    if (menuTimer) clearTimeout(menuTimer)
  })

  const plBtn = sbtn('', lab.players || 'players', lab.players_hide || 'hide', () => {
    S.panel = !S.panel
    applyPanel()
    togglePanelButton(left.querySelector('.rr-col-left'), S.panel, true)
    togglePanelButton(ptab, S.panel, true)
    layout()
    draw()
  })
  const dpBtn = sbtn('', lab.duels || 'duels', lab.duels_hide || 'hide', () => {
    S.dpanel = !S.dpanel
    applyPanel()
    togglePanelButton(right.querySelector('.rr-col-right'), S.dpanel, false)
    togglePanelButton(dtab, S.dpanel, false)
    layout()
    draw()
  })
  // the names on the map (the weapons stay)
  const lbBtn = sbtn('', lab.labels || 'names', lab.labels_hide || 'hide', () => {
    S.labels = !S.labels
    applyPanel()
    draw()
  })
  const resetBtn = sbtn('', 'reset', lab.view_reset || 'reset view', () => resetView())
  // Full screen: the HOST element goes full screen, not the player inside it - a
  // round switch replaces the player, and the browser would leave the mode.
  // Inside a shadow root document.fullscreenElement is the shadow host; the
  // root's own property names the real element.
  // When the browser refuses (or has no such mode) the host fills the WINDOW
  // instead, as a popover: the top layer is above everything of the page.
  const isScreen = () => {
    const rn = box.getRootNode()
    const e = (rn && rn.fullscreenElement) || document.fullscreenElement
    return !!e && e === box
  }
  const isFill = () => box.hasAttribute('popover')
  const isFull = () => isScreen() || isFill()
  function fillWindow() {
    if (!box.showPopover || isFill()) return
    box.setAttribute('popover', 'auto') // Escape closes it
    box.showPopover()
    onFull()
  }
  function toggleFull() {
    if (isFill()) {
      box.hidePopover()
      return
    }
    if (isScreen()) {
      document.exitFullscreen()
      return
    }
    let pr = null
    try {
      pr = box.requestFullscreen ? box.requestFullscreen() : null
    } catch (err) {
      /* refused */
    }
    if (pr && pr.catch) pr.catch(fillWindow)
    else if (!pr) fillWindow()
  }
  const onPop = (e) => {
    if (e.target !== box || e.newState !== 'closed') return
    box.removeAttribute('popover') // a closed popover is not displayed at all
    onFull()
  }
  box.addEventListener('toggle', onPop)
  disposers.push(() => box.removeEventListener('toggle', onPop))
  const fullBtn = sbtn('full', 'full', lab.full || 'full screen', () => toggleFull())
  if (!box.requestFullscreen && !box.showPopover) fullBtn.style.display = 'none'
  const onFull = () => {
    const on = isFull()
    fullBtn.innerHTML = on ? ICO.unfull : ICO.full
    fullBtn.title = on ? lab.full_exit || 'exit full screen' : lab.full || 'full screen'
    fullBtn.setAttribute('aria-label', fullBtn.title)
    layout()
    draw()
  }
  document.addEventListener('fullscreenchange', onFull)
  disposers.push(() => document.removeEventListener('fullscreenchange', onFull))
  const timeLab = el('span', 'rr-time')
  const timeNow = el('b'),
    timeEnd = el('span')
  timeLab.append(timeNow, timeEnd)
  const lockChip = el('span', 'rr-lock', lab.locked || '')
  const dLab = el('span', 'rr-glab'),
    rLab = el('span', 'rr-glab', (lab.round || 'R') + ' ' + d.round)
  ctl.append(
    group(
      'tr',
      playBtn,
      sbtn('', 'start', lab.restart || 'restart', () => {
        setPlaying(false)
        t = winStart()
        sync()
        draw()
      }),
      spdWrap,
      timeLab,
    ),
    group('rn', rPrev, rLab, rNext),
    group('dl', dPrev, dLab, dNext, exitBtn, lockChip),
    group('vw', lbBtn, plBtn, dpBtn, resetBtn, fullBtn),
  )

  function jumpDuel(dir) {
    if (!d.duels.length) return
    let best = null
    d.duels.forEach((z, k) => {
      const dt = dir > 0 ? z.a - t : t - z.b
      if (dt > 0 && (best === null || dt < best.dt)) best = { dt: dt, i: k }
    })
    if (best === null) best = { i: dir > 0 ? 0 : d.duels.length - 1 }
    selectDuel(best.i)
  }
  function selectDuel(i) {
    sel = i
    const z = duelAt(sel)
    if (z && (t < z.a || t > z.b)) t = z.a
    t = clampT(t)
    sync()
    draw()
  }
  function exitDuel() {
    sel = -1
    sync()
    draw()
  }
  const toggleDuel = (i) => {
    if (sel === i) exitDuel()
    else selectDuel(i)
  }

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
      if (playing) setPlaying(false)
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
    const w = tl.clientWidth || W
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
    scrubbing = true
    if (playing) setPlaying(false)
    seek(tickAt(e))
  })
  track.addEventListener('pointermove', (e) => {
    if (scrubbing) seek(tickAt(e))
  })
  track.addEventListener('pointerup', () => {
    scrubbing = false
  })
  track.addEventListener('pointercancel', () => {
    scrubbing = false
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
    if (playing) setPlaying(false)
    const st = e.shiftKey ? d.tr : d.step
    if (k === 'Home') seek(winStart())
    else if (k === 'End') seek(winEnd())
    else seek(t + (k === 'ArrowLeft' ? -st : st))
  })
  function seek(x) {
    t = clampT(x)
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

  // ---------- right: EVERY duel of the round ---------------------------------------------------
  const cardEls = []
  function buildCards() {
    right.replaceChildren()
    const rh = el('div', 'rr-rh')
    rh.appendChild(el('span', 'rr-lt', (lab.duels || 'duels') + (d.duels.length ? ' \u00B7 ' + d.duels.length : '')))
    // the panel's own collapse button (the transport toggle brings it back)
    const colR = el('button', 'rr-eye rr-col', '\u2013')
    colR.type = 'button'
    colR.title = lab.duels_hide || 'hide'
    colR.setAttribute('aria-label', colR.title)
    colR.addEventListener('click', () => {
      S.dpanel = false
      applyPanel()
      togglePanelButton(colR, false, false)
      togglePanelButton(dtab, false, false)
      layout()
      draw()
    })
    colR.classList.add('rr-col-right')
    rh.appendChild(colR)
    right.appendChild(rh)
    if (!d.duels.length) {
      right.appendChild(el('div', 'rr-noduels', lab.no_duels || ''))
      return
    }
    d.duels.forEach((z, i) => {
      const c = el('button', 'rr-card')
      c.type = 'button'
      // the kill-feed line: killer, the weapon with the headshot / modifier
      // icons, victim (text only without icons); the numbers under it
      const top = el('div', 'rr-ch')
      const kn = el('span', 'rr-kn', z.kn)
      const vn = el('span', 'rr-vn', z.vn)
      kn.style.color = sideCol(sideOf(z.ki))
      vn.style.color = sideCol(sideOf(z.vi))
      const meta = el('span', 'rr-cmeta')
      const wIco = iconEl(z.w, wl(z.w), iconH(z.w, 20, 16))
      if (wIco) meta.appendChild(wIco)
      else if (z.w) meta.appendChild(el('span', null, z.w))
      if (z.hs) {
        const hsIco = iconEl('headshot', lab.hs || 'HS', 16)
        meta.appendChild(hsIco || el('span', null, lab.hs || 'HS'))
      }
      for (const [flag, key, text] of [
        [z.wb, 'wallbang', lab.wallbang || 'wallbang'],
        [z.ns, 'noscope', lab.noscope || 'noscope'],
        [z.sm, 'smoke_kill', lab.smoke_kill || 'through smoke'],
        [z.bl, 'flashed_kill', lab.flashed_kill || 'flashed'],
      ]) {
        if (!flag) continue
        const f = iconEl(key, text, 15)
        if (f) meta.appendChild(f)
        else meta.appendChild(el('span', null, text))
      }
      top.append(kn, meta, vn)
      const sub = el('div', 'rr-csub')
      const numBits = [z.dist != null ? z.dist + ' u' : '', z.dur != null ? z.dur + ' s' : ''].filter(Boolean)
      sub.append(el('b', 'rr-ctm2', fmtT((z.tk - T0) / d.tr)), ...numBits.map((x) => el('span', null, x)))
      const nums = numBits.join(' \u00B7 ')
      const ariaBits = [
        wl(z.w) || z.w,
        z.hs ? lab.hs || 'HS' : '',
        z.wb ? lab.wallbang || '' : '',
        z.ns ? lab.noscope || '' : '',
        z.sm ? lab.smoke_kill || '' : '',
        z.bl ? lab.flashed_kill || '' : '',
        nums,
      ]
        .filter(Boolean)
        .join(' \u00B7 ')
      c.setAttribute('aria-label', z.kn + ' > ' + z.vn + (ariaBits ? ' \u00B7 ' + ariaBits : ''))
      c.append(top, sub)
      c.addEventListener('click', () => toggleDuel(i))
      right.appendChild(c)
      cardEls.push(c)
    })
  }

  const { buildLeft, lrows, updateLeft } = createPlayerPanel({
    P,
    S,
    applyPanel,
    blindAt,
    d,
    draw,
    iconEl,
    iconH,
    lab,
    layout,
    left,
    ptab,
    setHover,
    state,
    togglePanelButton,
    visible,
    wl,
    live: {
      get t() {
        return t
      },
    },
  })

  let hov = -1
  function setHover(pi) {
    if (hov === pi) return
    hov = pi
    for (const lr of lrows) lr.row.classList.toggle('hov', lr.pi === pi)
    if (!playing) draw()
  }
  function applyPanel() {
    lbBtn.classList.toggle('on', !!S.labels)
    lbBtn.title = S.labels ? lab.labels_hide || 'hide' : lab.labels_show || 'show'
    lbBtn.setAttribute('aria-label', lbBtn.title)
    grid.classList.toggle('nolf', !S.panel)
    grid.classList.toggle('nord', !S.dpanel)
    plBtn.classList.toggle('on', !!S.panel)
    dpBtn.classList.toggle('on', !!S.dpanel)
    plBtn.title = S.panel ? lab.players_hide || 'hide' : lab.players_show || 'show'
    plBtn.setAttribute('aria-label', plBtn.title)
    dpBtn.title = S.dpanel ? lab.duels_hide || 'hide' : lab.duels_show || 'show'
    dpBtn.setAttribute('aria-label', dpBtn.title)
  }

  function togglePanelButton(colEl, panelState, isLeft) {
    if (!colEl) return
    if (colEl.classList.contains('rr-tab')) {
      // edge tab button: show when panel is hidden, hide when panel is visible
      colEl.style.display = panelState ? 'none' : ''
    } else if (colEl.classList.contains('rr-col-left') || colEl.classList.contains('rr-col-right')) {
      // header collapse button: show when panel is visible, hide when panel is hidden
      if (panelState) {
        colEl.textContent = '\u2013' // minus sign
        colEl.title = isLeft ? lab.players_hide || 'hide' : lab.duels_hide || 'hide'
        colEl.setAttribute('aria-label', colEl.title)
        colEl.style.display = ''
      } else {
        colEl.style.display = 'none'
      }
    }
  }

  const { buildDuelPanel, drawDuelPanel, sizeCharts } = createDuelPanel({
    C,
    FF,
    P,
    T0,
    THR,
    d,
    duelAt,
    duelWrap,
    iconEl,
    iconH,
    lab,
    seek,
    setPlaying,
    sideCol,
    wl,
    live: {
      get playing() {
        return playing
      },
      get sel() {
        return sel
      },
      get t() {
        return t
      },
    },
  })

  const ctx = cvs.getContext('2d')
  const imgs = []
  const twoPanels = !!(d.radar && d.radar.lo)
  // What is drawn of a radar image is a toned-down copy: the art is the
  // background, the only saturated colours on the map are the two teams.
  // bounds[i] is where the art really is (the images have wide empty margins):
  // the map is fitted by it, not by the whole image.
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
    hud.style.left = Math.round(narrow ? W / 2 : ((S.panel ? left.offsetWidth || 0 : 0) + W - (S.dpanel ? right.offsetWidth || 0 : 0)) / 2) + 'px'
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

  // ---------- the canvas hover: the marker under the pointer -------------
  // Only a MARKER reacts, never a name (names move out of each other's way, a
  // name under the pointer would jump). The nearest one wins, the living
  // before the dead. It is looked up on every frame: while the round plays
  // the players move under a still pointer. There is no tooltip: the name shows
  // above the marker and the card on the left is outlined.
  let mouse = null
  function hoverAt() {
    let b = null,
      best = Infinity
    if (!pan) {
      for (const c of marks) {
        const dist = Math.hypot(mouse.x - c.x, mouse.y - c.y)
        if (dist > c.r) continue
        const rank = dist + (c.al ? 0 : 1000)
        if (rank < best) {
          best = rank
          b = c
        }
      }
    }
    setHover(b ? b.pi : -1)
  }
  cvs.addEventListener('pointermove', (e) => {
    mouse = { x: e.offsetX, y: e.offsetY }
    hoverAt()
  })
  cvs.addEventListener('pointerleave', () => {
    mouse = null
    setHover(-1)
  })

  // ---------- interpolated player state -------------------------------------------------------------------------
  function state(p, tick) {
    const n = p.x.length
    if (!n) return null
    const f = (tick - d.t0) / d.step
    let i0 = Math.floor(f)
    const i1 = Math.max(0, Math.min(i0 + 1, n - 1))
    i0 = Math.max(0, Math.min(i0, n - 1))
    const fr = Math.max(0, Math.min(1, f - i0))
    const num = (a, b) => (a == null || b == null ? (a == null ? b : a) : a + (b - a) * fr)
    const yA = p.yaw[i0],
      yB = p.yaw[i1]
    let yaw = num(yA, yB)
    if (yA != null && yB != null) yaw = yA + (((yB - yA + 540) % 360) - 180) * fr // shortest arc
    const al = p.al ? !!p.al[i0] : true
    return {
      x: num(p.x[i0], p.x[i1]),
      y: num(p.y[i0], p.y[i1]),
      yaw: yaw,
      hp: p.hp ? p.hp[i0] : null,
      al: al,
      lvl: p.lvl ? (p.lvl[i0] ? 1 : 0) : 0,
    }
  }
  // ---------- drawing --------------------------------------------------------------------------------------------------
  // ---------- weapon icons on the canvas --------------------------------------------------
  // The silhouettes are TINTED through the alpha mask, never through the
  // file's own fill (grenades carry none and would stay black): the icon is
  // drawn into a throwaway canvas, then `source-in` with the team colour
  // keeps exactly the painted pixels and recolours them.
  const iconImgs = {} // key -> HTMLImageElement (loading promise cached)
  const iconTinted = {} // "key|color" -> canvas of the tinted silhouette
  const loadIconImg = (key) => {
    const m = IC[key]
    if (!m) return Promise.resolve(null)
    if (iconImgs[key]) return iconImgs[key]
    iconImgs[key] = new Promise((res) => {
      const im = new Image()
      im.onload = () => res(im)
      im.onerror = () => res(null)
      im.src = m[0]
    })
    return iconImgs[key]
  }
  function tintedIcon(key, color, h) {
    if (!IC[key] || !color) return null
    const k = DPR()
    const ck = key + '|' + color + '|' + h + '|' + k
    if (iconTinted[ck]) return iconTinted[ck]
    const m = IC[key]
    const ar = m[1] && m[2] ? m[1] / m[2] : 1
    const w = Math.max(1, Math.round(h * ar))
    const cv = document.createElement('canvas')
    cv.width = Math.round((w + 2 * ICON_PAD) * k)
    cv.height = Math.round((h + 2 * ICON_PAD) * k)
    return (iconTinted[ck] = { c: cv, x: cv.getContext('2d'), w: w, h: h, k: k, ready: false, im: null })
  }
  // the icon cache is filled while the radar images load; draw() runs again
  // on every Image.onload, so the icons pop in with the same mechanism
  let iconsLoading = false
  function loadIcons() {
    if (iconsLoading) return
    iconsLoading = true
    Object.keys(IC).forEach((key) => {
      loadIconImg(key)
    })
  }
  loadIcons()
  function drawIcon(key, x, y, color, h) {
    // draws the silhouette centered on (x, y); returns true when painted
    const t = tintedIcon(key, color, h)
    if (!t) return false
    if (!t.ready) {
      // not tinted yet: tint as soon as the source image has loaded
      // ONCE: every frame comes here until the image is there, and a second
      // pass would lay one more halo over the first
      if (!t.asked) {
        t.asked = true
        loadIconImg(key).then((im) => {
          if (!im) {
            t.ready = true
            return
          }
          t.im = im
          const tw = Math.max(1, Math.round(t.w * t.k)),
            th = Math.max(1, Math.round(t.h * t.k))
          const tc = document.createElement('canvas')
          tc.width = tw
          tc.height = th
          const tx = tc.getContext('2d')
          tx.drawImage(im, 0, 0, tw, th)
          tx.globalCompositeOperation = 'source-in'
          tx.fillStyle = color
          tx.fillRect(0, 0, tw, th)
          // the halo: a dark blur under the silhouette
          t.x.shadowColor = rgba(C.bg, 0.75)
          t.x.shadowBlur = 1.5 * t.k
          const off = Math.round(ICON_PAD * t.k)
          t.x.drawImage(tc, off, off)
          t.ready = true
          draw()
        })
      }
      return false
    }
    if (!t.im) return false
    ctx.drawImage(t.c, Math.round(x - t.w / 2) - ICON_PAD, Math.round(y - t.h / 2) - ICON_PAD, t.w + 2 * ICON_PAD, t.h + 2 * ICON_PAD)
    return true
  }

  function drawBg() {
    ctx.clearRect(0, 0, W, H)
    ctx.fillStyle = C.bg || 'transparent'
    ctx.fillRect(0, 0, W, H)
    const n = twoPanels ? 2 : 1
    for (let i = 0; i < n; i++) {
      const p = panels[i]
      if (!p) continue
      if (d.radar && imgs[i] && imgs[i].complete && imgs[i].naturalWidth) {
        const sz = d.radar.size * p.fit * p.v.z
        ctx.drawImage(toned[i] || imgs[i], p.ox + p.v.dx, p.oy + p.v.dy, sz, sz)
      } else if (!d.radar && d.gridb) {
        ctx.strokeStyle = C.grid
        ctx.lineWidth = 1
        const g = d.gridb,
          stepU = 500
        for (let gx = Math.ceil(g.minx / stepU) * stepU; gx <= g.maxx; gx += stepU) {
          const a = toPx(0, gx, g.miny),
            b = toPx(0, gx, g.maxy)
          ctx.beginPath()
          ctx.moveTo(a[0], a[1])
          ctx.lineTo(b[0], b[1])
          ctx.stroke()
        }
        for (let gy = Math.ceil(g.miny / stepU) * stepU; gy <= g.maxy; gy += stepU) {
          const a = toPx(0, g.minx, gy),
            b = toPx(0, g.maxx, gy)
          ctx.beginPath()
          ctx.moveTo(a[0], a[1])
          ctx.lineTo(b[0], b[1])
          ctx.stroke()
        }
      }
      if (twoPanels && lab['lvl' + i]) {
        ctx.fillStyle = C.text
        ctx.font = '600 13px ' + FF
        ctx.textAlign = 'center'
        ctx.fillText(lab['lvl' + i], lvl[i].x, lvl[i].ty)
      }
    }
  }

  // text with a thin halo so names stay readable on top of the radar art
  function halo(text, x, y) {
    ctx.lineWidth = 2
    ctx.strokeStyle = rgba(C.bg, 0.7)
    ctx.strokeText(text, x, y)
    ctx.fillText(text, x, y)
  }

  // ---------- grenades: the flights, then what they did where they landed --------
  // Every grenade is in the colour of its thrower's side (as his tracers), with the
  // kill-feed icon of the kind on it: a smoke or a fire shows its icon in the
  // middle of the area for as long as it lasts, a flying grenade is its icon.
  const { disc, drawNadeFlights, drawNadeFx, pxLen } = createNades({
    C,
    IC,
    P,
    ctx,
    d,
    drawIcon,
    sideCol,
    sideOf,
    toPx,
    visible,
    live: {
      get t() {
        return t
      },
    },
  })

  function drawTracers() {
    const fade = 0.22 * d.tr
    for (const sh of d.shots) {
      const tk = sh[0],
        p = sh[1] >= 0 ? P[sh[1]] : null
      if (!visible(p) || tk > t || t - tk > fade) continue
      const s = state(p, tk)
      if (!s || s.x == null) continue
      const a = ((s.yaw == null ? 0 : s.yaw) * Math.PI) / 180
      const a0 = toPx(s.lvl, s.x, s.y)
      const b0 = toPx(s.lvl, s.x + Math.cos(a) * 700, s.y + Math.sin(a) * 700)
      ctx.globalAlpha = 0.7 * (1 - (t - tk) / fade)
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
    const R0 = Math.max(6.5, Math.min(8, H / 85))
    const ord = []
    P.forEach((p, pi) => {
      if (!visible(p)) return
      const s = state(p, t)
      if (!s || s.x == null || s.y == null) return
      const q = toPx(s.lvl, s.x, s.y)
      const pn = panels[s.lvl] || panels[0]
      // the markers grow with the zoom, much slower than the map
      const k = pn ? Math.max(0.9, Math.min(1.5, Math.pow(pn.v.z, 0.3))) : 1
      const hot = pi === hov || (!!z && (z.ki === pi || z.vi === pi))
      ord.push({ p: p, pi: pi, s: s, px: q[0], py: q[1], R: R0 * k, hot: hot, bl: s.al ? blindAt(pi, t) : null, w: '' })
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
      if (s.al) it.w = weaponAt(it.p, t)
      marks.push({ x: px, y: py, r: s.al ? R + 5 : 9, pi: it.pi, al: s.al })
      if (!s.al) {
        // the skull of the icon set in a washed-out team colour; the cross
        // stays as the no-icon fallback. The name shows on hover only
        ctx.globalAlpha = it.pi === hov ? 1 : 0.6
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
      const inv = (runAt(p.inv, t) || [0, []])[1]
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
      if (valAt(p.dg, t, 0) === 1 && drawIcon('defuse', sx, py, INK, 14)) sx += 11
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
      if (!s.al && it.pi !== hov) continue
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
    const ord = playerDrawables(duelAt(sel))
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
      if (!visible(v) || tk > t || t - tk > fadeHit) continue
      const s = state(v, tk)
      if (!s || s.x == null) continue
      const q = toPx(s.lvl, s.x, s.y),
        px = q[0],
        py = q[1]
      const k = 1 - (t - tk) / fadeHit,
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
      if (!visible(v) || tk > t || t - tk > fadeKill) continue
      const s = state(v, tk)
      if (!s || s.x == null) continue
      const q = toPx(s.lvl, s.x, s.y),
        px = q[0],
        py = q[1]
      ctx.globalAlpha = 1 - (t - tk) / fadeKill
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

  // ---------- legend + howto ------------------------------------------------------------------------------------------------
  const leg = el('div', 'rr-legend')
  // a grenade in the legend: its icon (the colour is the thrower's side)
  const nadeLeg = (k) => {
    const s = el('span')
    const ic = iconEl(NADE_IC[k], lab['n_' + k] || k, 14, C.text2)
    s.append(ic || document.createTextNode('●'), document.createTextNode(' ' + (lab['n_' + k] || k)))
    return s
  }
  const deadLeg = el('span')
  deadLeg.append(iconEl('skull', lab.dead || 'dead', 14) || document.createTextNode('\u2715 '), document.createTextNode(' ' + (lab.dead || 'dead')))
  leg.append(
    mark('rr-dot', C.ct, 'CT'),
    mark('rr-dot', C.t, 'T'),
    deadLeg,
    el('span', null, '\u2014 ' + (lab.shot || 'shot')),
    el('span', null, '\u2726 ' + (lab.hit || 'hit')),
    mark('rr-legline', C.ct, lab.leg_ct || 'CT kill'),
    mark('rr-legline', C.t, lab.leg_t || 'T kill'),
    ...['smoke', 'molotov', 'flash', 'he'].map((k) => nadeLeg(k)),
  )
  const help = el('details', 'rr-help')
  help.append(el('summary', null, lab.howto_title || '?'), leg)
  if (lab.howto) help.appendChild(el('div', 'rr-howto', lab.howto))
  help.open = !!S.help
  help.addEventListener('toggle', () => {
    S.help = help.open
  })
  box.appendChild(help)

  // ---------- sync / draw ------------------------------------------------------------------------------------------------------------
  let builtSel = null
  function sync() {
    playBtn.innerHTML = playing ? ICO.pause : ICO.play
    playBtn.title = playing ? lab.pause || 'pause' : lab.play || 'play'
    playBtn.setAttribute('aria-label', playBtn.title)
    spdBtn.textContent = spdTxt(speed) + ' \u25BE'
    spdBtn.title = (lab.speed || 'speed') + ' ' + spdTxt(speed)
    spdBtn.setAttribute('aria-label', spdBtn.title)
    spdItems.forEach((b, i) => {
      const on = SPEEDS[i] === speed
      b.classList.toggle('on', on)
      b.setAttribute('aria-checked', on ? 'true' : 'false')
    })
    const z = duelAt(sel)
    // hidden, never removed: the buttons to the right of the exit button keep
    // their place when a duel is picked
    exitBtn.style.visibility = z ? 'visible' : 'hidden'
    exitBtn.disabled = !z
    lockChip.style.visibility = z ? 'visible' : 'hidden'
    if (z) lockChip.title = lockChip.textContent = z.kn + ' \u25B8 ' + z.vn
    dLab.textContent = (lab.duel || 'duel') + ' ' + (z ? sel + 1 : '\u2013') + '/' + d.duels.length
    dPrev.disabled = dNext.disabled = !d.duels.length
    const ri = roundIdx()
    rPrev.disabled = ri <= 0
    rNext.disabled = ri < 0 || ri >= d.rounds.length - 1
    segs.forEach((s, i) => s.classList.toggle('sel', sel === i))
    cardEls.forEach((c, i) => c.classList.toggle('cur', sel === i))
    if (z) {
      const aP = pct(z.a) * 100,
        bP = pct(z.b) * 100
      dimA.style.display = ''
      dimB.style.display = ''
      dimA.style.left = '0%'
      dimA.style.width = Math.max(0, aP) + '%'
      dimB.style.left = bP + '%'
      dimB.style.width = Math.max(0, 100 - bP) + '%'
    } else {
      dimA.style.display = 'none'
      dimB.style.display = 'none'
    }
    track.setAttribute('aria-valuemin', z ? z.a : d.t0)
    track.setAttribute('aria-valuemax', z ? z.b : d.t1)
    if (builtSel !== sel) {
      builtSel = sel
      buildDuelPanel()
    }
  }

  // ---------- the round clock over the map: the time left, then the bomb ----------
  // Like the game's own, numbers and icons only: the round's time left (red in the
  // last 10 s; the freeze counts down first, grey); while a T plants, his time left
  // under it; once the bomb is down, the time to the explosion in red; while a CT
  // defuses, his time left under it (the kit icon when he has one: 5 s, else 10 s;
  // red when it ends after the explosion); then how the round ended.
  const { drawBomb, hud, updateHud } = createBombHud({
    C,
    P,
    T0,
    ctx,
    d,
    disc,
    drawIcon,
    iconEl,
    lab,
    pxLen,
    sideCol,
    state,
    toPx,
    wrap,
    live: {
      get t() {
        return t
      },
    },
  })

  function draw() {
    drawBg()
    drawNadeFx() // under the players: a smoke must not hide who stands in it
    drawBomb()
    drawTracers()
    drawNadeFlights()
    drawPlayers()
    drawImpacts()
    drawDuelPanel()
    updateHud()
    updateLeft()
    cardEls.forEach((c, i) => c.classList.toggle('up', !!(d.duels[i] && d.duels[i].b > t)))
    timeNow.textContent = fmtT((t - T0) / d.tr)
    timeEnd.textContent = fmtT((winEnd() - T0) / d.tr)
    const at = Math.max(0, Math.min(1, pct(t))) * 100 + '%'
    ph.style.left = at
    fill.style.width = at
    track.setAttribute('aria-valuenow', Math.round(t))
    // nothing to reset while the map is where it was put
    const still = !panels.some((p) => p && (p.v.z !== 1 || p.v.dx || p.v.dy))
    if (resetBtn.disabled !== still) resetBtn.disabled = still
    if (mouse) hoverAt()
    S.st = { t: t, playing: playing, sel: sel, speed: speed, hidden: Object.keys(S.hidden), z: panels.map((p) => (p ? p.v.z : 1)) }
  }

  // ---------- init ------------------------------------------------------------------------------------------------------------------------
  applyPanel()
  togglePanelButton(left.querySelector('.rr-col-left'), S.panel, true)
  togglePanelButton(right.querySelector('.rr-col-right'), S.dpanel, false)
  togglePanelButton(ptab, S.panel, true)
  togglePanelButton(dtab, S.dpanel, false)
  buildRounds()
  layout()
  buildLeft()
  buildCards()
  sync()
  draw()
  if (isFull()) onFull()
  const slide = requestAnimationFrame(() => requestAnimationFrame(() => left.classList.add('slide')))
  disposers.push(() => cancelAnimationFrame(slide))
  // re-layout only on a real size change of the player or the map frame: the
  // canvas height is the wrap's own, and setting it does not resize the wrap,
  // so reacting to our own edits cannot loop the observer
  if (typeof ResizeObserver !== 'undefined') {
    const ro = new ResizeObserver(() => {
      const bw = box.getBoundingClientRect().width,
        cw = wrap.clientWidth,
        ch = wrap.clientHeight
      if (Math.abs(bw - lastBW) < 1 && Math.abs(cw - lastW) < 1 && Math.abs(ch - lastWH) < 1) return
      layout()
      draw()
    })
    ro.observe(box)
    ro.observe(wrap)
    disposers.push(() => ro.disconnect())
  }
  // The page above the player changes height after it mounted: the loading bar and
  // the previous view's leftovers go away when the run ends, which moves the player
  // up. Measured with them, the map was short and the layout was fixed on the wrong
  // height for good. The page's own
  // size changes are watched; the map height does not depend on what is above
  // or under it changing back, so this cannot loop.
  if (typeof ResizeObserver !== 'undefined') {
    let pRaf = null
    const po = new ResizeObserver(() => {
      if (pRaf != null) return
      pRaf = requestAnimationFrame(() => {
        pRaf = null
        const under = ctl.offsetHeight + tl.offsetHeight + roundsEl.offsetHeight || 200
        if (Math.abs(aboveOf() - lastAbove) < 1 && Math.abs(under - lastUnder) < 1) return
        layout()
        draw()
      })
    })
    po.observe(document.body)
    disposers.push(() => {
      po.disconnect()
      if (pRaf != null) cancelAnimationFrame(pRaf)
    })
  }
  // the ResizeObserver only sees widths: the height of the window (and a
  // browser without the observer) comes through the window's resize event
  let rzRaf = null
  const onWinResize = () => {
    if (rzRaf != null) return
    rzRaf = requestAnimationFrame(() => {
      rzRaf = null
      const bw = box.getBoundingClientRect().width
      if ((window.innerHeight || 900) === lastVH && Math.abs(bw - lastBW) < 1) return
      layout()
      draw()
    })
  }
  window.addEventListener('resize', onWinResize)
  disposers.push(() => {
    window.removeEventListener('resize', onWinResize)
    if (rzRaf != null) cancelAnimationFrame(rzRaf)
  })
  disposers.push(() => box.remove())
  return cleanup
}
