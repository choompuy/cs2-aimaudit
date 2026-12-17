// 2D replay front end (mounted by components/ReplayCanvas.tsx). The Python side
// (ui/roundrep.py: round_payload) builds the whole model; this file only
// interpolates, draws and animates. No request happens while playing - the
// one trigger is a click on the rounds bar ("rnd").
//
// Per-browser state that must survive a round switch (the payload is
// replaced, this function runs again) lives on root.__rr: which players are
// hidden from the map, the players panel, the speed and the zoom / pan.
import { btn, el, mixHex, rgba } from './helpers.js'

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

  const fmtT = (sec) => {
    // before the freeze ends the clock is negative; a whole second shows once it is full
    if (sec < 0) return '-' + fmtT(Math.ceil(-sec))
    sec = Math.floor(sec + 1e-6)
    return Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0')
  }
  const lab = d.lab || {}
  const C = d.col || {}
  const P = d.players || []
  // glyphs of how a round ended / what the bomb did - the FALLBACK when the
  // icon of a badge is missing; every use also carries a title / text label
  const WHY_GLYPH = { bomb: '\u{1F4A5}', defuse: '\u2702', elim: '\u2620', time: '\u23F1', surrender: '\u2691', hostage: '\u2691', draw: '\u2691' }
  const BOMB_GLYPH = { plant: '\u{1F4A3}', defuse: '\u2702', boom: '\u{1F4A5}' }
  // the icons of the same things (ui/icons.py): silhouettes in the CS2
  // kill-feed style, delivered in d.icons (the whole set)
  const WHY_ICON = { bomb: 'bomb_explode', defuse: 'defuse', elim: 'skull', time: 'hourglass' }
  const BOMB_ICON = { plant: 'bomb', defuse: 'defuse', boom: 'bomb_explode' }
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
  const GRENADES = ['hegrenade', 'flashbang', 'smokegrenade', 'molotov', 'incgrenade', 'decoy']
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
  let host = root.querySelector('.rr-host')
  if (!host) {
    host = el('div', 'rr-host')
    root.appendChild(host)
  }
  host.replaceChildren()
  const box = el('div', 'rr')
  host.appendChild(box)
  // team colours as custom properties for the DOM
  for (const [ck, v] of [
    ['ct', C.ct],
    ['t', C.t],
  ]) {
    if (v) box.style.setProperty('--rr-' + ck, v)
  }
  const FF = (root.isConnected && window.getComputedStyle ? window.getComputedStyle(box).fontFamily : '') || 'system-ui, sans-serif'

  const grid = el('div', 'rr-grid')
  const left = el('div', 'rr-left')
  const main = el('div', 'rr-main')
  const right = el('div', 'rr-right')
  grid.append(main)
  box.appendChild(grid)
  const wrap = el('div', 'rr-wrap')
  const cvs = document.createElement('canvas')
  // the player / duel panels float OVER the map: transparent chrome, the
  // cards keep their own surface
  wrap.append(cvs, left, right)
  // slim edge tabs bring a hidden panel back (the transport buttons do too)
  const ptab = el('button', 'rr-tab rr-tab-l', '\u203A')
  const dtab = el('button', 'rr-tab rr-tab-r', '\u2039')
  ptab.type = 'button'
  dtab.type = 'button'
  ptab.title = lab.players_show || 'show'
  dtab.title = lab.duels_show || 'show'
  ptab.setAttribute('aria-label', ptab.title)
  dtab.setAttribute('aria-label', dtab.title)
  ptab.addEventListener('click', () => {
    S.panel = true
    applyPanel()
    layout()
    draw()
  })
  dtab.addEventListener('click', () => {
    S.dpanel = true
    applyPanel()
    layout()
    draw()
  })
  wrap.append(ptab, dtab)
  const ctl = el('div', 'rr-ctl')
  const tl = el('div', 'rr-tl')
  const roundsEl = el('div', 'rr-rounds')
  main.append(wrap, ctl, tl, roundsEl)
  const duelWrap = el('div', 'rr-duelp hid')
  box.appendChild(duelWrap)

  // ---------- state ---------------------------------------------------------
  const SPEEDS = [0.1, 0.25, 0.5, 1, 2, 4]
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
  const sideCls = (side) => (side === 'CT' ? 'ct' : side === 'T' ? 't' : '')
  const visible = (p) => !!p && !S.hidden[p.sid]
  const spdTxt = (s) => s + 'x'
  const money = (v) => '$' + Math.round(v).toLocaleString('en-US').replace(/,/g, '\u2009')

  // ---------- slowly changing state of a player: [[tick, ...value]] runs ----------------------
  function runAt(runs, tick) {
    if (!runs || !runs.length) return null
    let r = runs[0]
    for (const x of runs) {
      if (x[0] <= tick) r = x
      else break
    }
    return r
  }
  const valAt = (runs, tick, dflt) => {
    const r = runAt(runs, tick)
    return r ? r[1] : dflt
  }
  function armorKey(a, h) {
    if (h) return a > 50 ? 'armor_helmet' : 'armor_half_helmet'
    if (a <= 0) return 'armor_none'
    return a > 50 ? 'armor_full' : 'armor_half'
  }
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
  const countKeys = (keys) => {
    const c = {}
    for (const k of keys) c[k] = (c[k] || 0) + 1
    return c
  }

  // ---------- controls --------------------------------------------------------------------
  // Lucide icons (ISC License, see THIRD_PARTY_LICENSES.md): static markup,
  // no data inside, so the innerHTML of a button is safe by construction
  const svg = (body, fill) =>
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="' +
    (fill || 'none') +
    '" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    body +
    '</svg>'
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
    layout()
    draw()
  })
  const dpBtn = sbtn('', lab.duels || 'duels', lab.duels_hide || 'hide', () => {
    S.dpanel = !S.dpanel
    applyPanel()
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
    const rn = host.getRootNode()
    const e = (rn && rn.fullscreenElement) || document.fullscreenElement
    return !!e && e === host
  }
  const isFill = () => host.hasAttribute('popover')
  const isFull = () => isScreen() || isFill()
  function fillWindow() {
    if (!host.showPopover || isFill()) return
    host.setAttribute('popover', 'auto') // Escape closes it
    host.showPopover()
    onFull()
  }
  function toggleFull() {
    if (isFill()) {
      host.hidePopover()
      return
    }
    if (isScreen()) {
      document.exitFullscreen()
      return
    }
    let pr = null
    try {
      pr = host.requestFullscreen ? host.requestFullscreen() : null
    } catch (err) {
      /* refused */
    }
    if (pr && pr.catch) pr.catch(fillWindow)
    else if (!pr) fillWindow()
  }
  const onPop = (e) => {
    if (e.target !== host || e.newState !== 'closed') return
    host.removeAttribute('popover') // a closed popover is not displayed at all
    onFull()
  }
  host.addEventListener('toggle', onPop)
  disposers.push(() => host.removeEventListener('toggle', onPop))
  const fullBtn = sbtn('full', 'full', lab.full || 'full screen', () => toggleFull())
  if (!host.requestFullscreen && !host.showPopover) fullBtn.style.display = 'none'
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
  const group = (cls, ...kids) => {
    const g = el('div', 'rr-grp ' + cls)
    g.append(...kids)
    return g
  }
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
      layout()
      draw()
    })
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

  // ---------- left: players, one list sorted by nickname, an eye each -----------------------------
  // Lucide (ISC License, see THIRD_PARTY_LICENSES.md) - static markup, no
  // data inside, so the innerHTML here is safe by construction
  const EYE_ON =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"/><circle cx="12" cy="12" r="3"/></svg>'
  const EYE_OFF =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.747 10.747 0 0 1-1.444 2.49"/><path d="M14.084 14.158a3 3 0 0 1-4.242-4.242"/><path d="M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143"/><path d="m2 2 20 20"/></svg>'
  // Lucide again (ISC): the kills / deaths marks of the card, static markup
  const SVG_O =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
  const ICO_KILLS = SVG_O + '<circle cx="12" cy="12" r="9"/><path d="M22 12h-4M6 12H2M12 6V2M12 22v-4"/></svg>'
  const ICO_SKULL =
    SVG_O +
    '<path d="m12.5 17-.5-1-.5 1h1z"/><path d="M15 22a1 1 0 0 0 1-1v-1a2 2 0 0 0 1.56-3.25 8 8 0 1 0-11.12 0A2 2 0 0 0 8 20v1a1 1 0 0 0 1 1z"/><circle cx="15" cy="12" r="1"/><circle cx="9" cy="12" r="1"/></svg>'
  const svgSpan = (markup, cls) => {
    const i = el('span', cls)
    i.innerHTML = markup
    return i
  }
  const lrows = []
  const sideHeads = {} // side -> the count span of its group header
  let masterEye = null
  function setEye(b, on, title) {
    b.innerHTML = on ? EYE_ON : EYE_OFF // static markup, no data inside
    b.title = title
    b.setAttribute('aria-label', title)
    b.setAttribute('aria-pressed', on ? 'true' : 'false')
  }
  // one count of the K/D line: [mark] number; iconKey swaps the drawn mark
  // for the icon set's silhouette (the deaths skull is the game's own)
  function kdCell(markup, cls, title, iconKey) {
    const w = el('span', 'rr-pk ' + cls)
    w.title = title
    const n = el('b', null, '0')
    const ic = iconKey ? iconEl(iconKey, title, 13) : null
    w.append(ic || svgSpan(markup, 'rr-pki'), n)
    return { w: w, n: n }
  }
  function buildLeft() {
    left.replaceChildren()
    lrows.length = 0
    for (const k in sideHeads) delete sideHeads[k]
    dens = ''
    const head = el('div', 'rr-lh')
    head.appendChild(el('span', 'rr-lt', lab.players || 'players'))
    masterEye = el('button', 'rr-eye')
    masterEye.type = 'button'
    masterEye.addEventListener('click', () => {
      const allOn = P.every(visible)
      for (const p of P) {
        if (allOn) S.hidden[p.sid] = true
        else delete S.hidden[p.sid]
      }
      applyHidden()
      draw()
    })
    head.appendChild(masterEye)
    // the panel's own collapse button (the transport toggle brings it back)
    const colL = el('button', 'rr-eye rr-col', '\u2013')
    colL.type = 'button'
    colL.title = lab.players_hide || 'hide'
    colL.setAttribute('aria-label', colL.title)
    colL.addEventListener('click', () => {
      S.panel = false
      applyPanel()
      layout()
      draw()
    })
    head.appendChild(colL)
    left.appendChild(head)
    let lastSide = null,
      grp = null
    P.forEach((p, pi) => {
      if (grp === null || p.side !== lastSide) {
        // a group per side (a column of its own in the stacked layout); the
        // players inside are sorted by nickname
        lastSide = p.side
        grp = el('div', 'rr-pg ' + sideCls(p.side))
        const th2 = el('div', 'rr-th ' + sideCls(p.side))
        const cntEl = el('span', null, (p.side === 'CT' ? 'CT' : p.side === 'T' ? 'T' : '?') + ' \u00B7 0')
        const cashEl = el('span', 'rr-th-m', '')
        th2.append(cntEl, cashEl)
        sideHeads[p.side] = { l: cntEl, m: cashEl }
        grp.appendChild(th2)
        left.appendChild(grp)
      }
      // a spectator-style card, no photo. EVERY element below is a slot of a
      // fixed size that exists whether it holds an icon or not, so nothing
      // moves when an icon appears or goes away (see roundrep.css):
      //   full: name | weapon armor HP
      //         K/D | grenades+kit bomb
      //         money speed | flashed / defusing
      //   cmp : the third line is gone, the money sits after the K/D
      //   mini: the name line only
      const row = el('div', 'rr-prow ' + sideCls(p.side))
      const eye = el('button', 'rr-eye')
      eye.type = 'button'
      eye.addEventListener('click', () => {
        if (S.hidden[p.sid]) delete S.hidden[p.sid]
        else S.hidden[p.sid] = true
        applyHidden()
        draw()
      })
      const nameCell = el('span', 'rr-pn')
      const nm = el('span', 'rr-pname', p.name)
      nm.title = p.name
      nameCell.append(nm)
      const wc = el('span', 'rr-pw')
      const ac = el('span', 'rr-pa')
      const hc = el('span', 'rr-php', '')
      const lineOf = (cls) => {
        const ln = el('div', cls)
        const l = el('span', 'rr-pl-l'),
          r = el('span', 'rr-pl-r')
        ln.append(l, r)
        return { ln: ln, l: l, r: r }
      }
      const L1 = lineOf('rr-pl1'),
        L2 = lineOf('rr-pl2'),
        L3 = lineOf('rr-pl3')
      L1.l.append(nameCell)
      // armor sits right before the HP number
      L1.r.append(wc, ac, hc)
      const kdLine = el('span', 'rr-pkd')
      const kk = kdCell(ICO_KILLS, 'rr-pkk', lab.pt_kills || 'Kills')
      const dk = kdCell(ICO_SKULL, 'rr-pdk', lab.pt_deaths || 'Deaths', 'skull')
      kdLine.append(kk.w, dk.w)
      const util = el('span', 'rr-putil')
      const bc = el('span', 'rr-pbm', '')
      L2.l.append(kdLine)
      // utility, then the bomb at the same spot at the right end
      L2.r.append(util, bc)
      const mc = el('span', 'rr-pm', '')
      const sp = el('span', 'rr-psp')
      const spv = el('b', 'rr-pspv', '')
      sp.append(spv)
      const ind = el('span', 'rr-pind') // defusing: its own slot, never next to the name
      L3.l.append(mc, sp)
      L3.r.append(ind)
      const lines = el('div', 'rr-pl')
      lines.append(L1.ln, L2.ln, L3.ln)
      // the HP as the card's background: the team colour fills the card from the left
      // up to hp% (a soft tint, the text stays readable)
      const bar = el('span', 'rr-pbar')
      const barf = el('i')
      bar.appendChild(barf)
      // blinded: a light wash over the card that runs out with the blindness and
      // the seconds left in the place of the eye (the eye is back on hover)
      const fw = el('span', 'rr-pfl')
      const fwi = el('i'),
        fws = el('b')
      const fic = iconEl('blind', null, 13)
      const fcol = el('span', 'rr-pfc')
      if (fic) fcol.appendChild(fic)
      fcol.appendChild(fws)
      fw.append(fwi, fcol)
      row.append(bar, fw, eye, lines)
      row.addEventListener('mouseenter', () => setHover(pi))
      row.addEventListener('mouseleave', () => setHover(-1))
      grp.appendChild(row)
      lrows.push({
        p: p,
        pi: pi,
        row: row,
        eye: eye,
        wc: wc,
        ac: ac,
        hc: hc,
        mc: mc,
        ind: ind,
        util: util,
        spv: spv,
        bc: bc,
        kn: kk.n,
        dn: dk.n,
        bar: bar,
        barf: barf,
        fwi: fwi,
        fws: fws,
        bl: false,
        bk: -1,
        bs: '',
        l2l: L2.l,
        l3l: L3.l,
        l1r: L1.r,
        kd: kdLine,
        wk: null,
        ak: null,
        us: null,
        is: null,
        hk: null,
        kv: -1,
        dv: -1,
        dd: null,
        hv: null,
        bw: -1,
        mv: undefined,
        sv: null,
      })
    })
    applyHidden()
    applyDensity(pickDensity())
  }
  // ---- density: how much of a card fits the height of the map ----
  // The card heights below are the ones of roundrep.css (rows 1.2 / 1.05 /
  // .95rem, padding .16rem, gap .12rem); the panel chrome is the header and a
  // header per team. The stacked layout has no height limit: always "full".
  let dens = ''
  function pickDensity() {
    if (box.classList.contains('narrow')) return 'full'
    const rem = parseFloat(window.getComputedStyle(document.documentElement).fontSize) || 16
    const groups = Math.max(1, Object.keys(sideHeads).length)
    const per = (H - (2.0 + 1.5 * groups + 0.35) * rem) / Math.max(1, P.length)
    if (per >= 3.48 * rem) return 'full'
    if (per >= 2.53 * rem) return 'cmp'
    return 'mini'
  }
  function applyDensity(tier) {
    if (tier === dens) return
    dens = tier
    left.dataset.dens = tier
    // the money lives on the third line; without that line it moves up behind the K/D.
    // The one-line card (a short map, ten players) keeps the K/D: it moves up into
    // the first line, before the weapon (the second line, with it, is hidden).
    for (const lr of lrows) {
      if (tier === 'full') lr.l3l.insertBefore(lr.mc, lr.l3l.firstChild)
      else lr.l2l.appendChild(lr.mc)
      if (tier === 'mini') lr.l1r.insertBefore(lr.kd, lr.l1r.firstChild)
      else lr.l2l.insertBefore(lr.kd, lr.l2l.firstChild)
    }
  }
  function applyHidden() {
    for (const lr of lrows) {
      const on = visible(lr.p)
      lr.row.classList.toggle('off', !on)
      setEye(lr.eye, on, (on ? lab.eye_hide || 'Hide from the map' : lab.eye_show || 'Show on the map') + ': ' + lr.p.name)
    }
    if (masterEye) {
      const allOn = P.every(visible)
      setEye(masterEye, allOn, allOn ? lab.eye_none || 'Hide all' : lab.eye_all || 'Show all')
    }
  }
  function updateLeft() {
    const sums = { CT: { mo: 0, n: 0, mon: false }, T: { mo: 0, n: 0, mon: false } }
    const aliveBySide = {}
    // match kills / deaths LIVE: what was before the round + the round's own
    // events up to the playhead (an enemy kill counts, a team kill / suicide not)
    const kdLive = P.map((p) => [(p.kd || [0, 0])[0], (p.kd || [0, 0])[1]])
    for (const k of d.kills) {
      if (k[0] > t) continue
      const ki = k[1],
        vi = k[2]
      if (vi >= 0 && kdLive[vi]) kdLive[vi][1] += 1
      if (ki >= 0 && vi >= 0 && ki !== vi && kdLive[ki] && P[ki].side !== P[vi].side) kdLive[ki][0] += 1
    }
    // This runs on EVERY frame while playing: each write below is guarded by
    // the value it last wrote, so a frame that changes nothing touches no DOM
    // (no style recalculation, no layout).
    for (const lr of lrows) {
      const p = lr.p
      const s = state(p, t)
      const alive = s ? s.al : false
      aliveBySide[p.side] = (aliveBySide[p.side] || 0) + (alive ? 1 : 0)
      if (lr.dd !== !alive) {
        lr.dd = !alive
        lr.row.classList.toggle('dead', !alive)
      }
      const kd = kdLive[lr.pi]
      if (lr.kv !== kd[0]) {
        lr.kv = kd[0]
        lr.kn.textContent = String(kd[0])
      }
      if (lr.dv !== kd[1]) {
        lr.dv = kd[1]
        lr.dn.textContent = String(kd[1])
      }
      const hp = s && s.hp != null ? s.hp : null
      // weapon in hands: icon with the localized tooltip, plain text without icons
      const w = alive ? weaponAt(p, t) : ''
      if (lr.wk !== w) {
        lr.wk = w
        lr.wc.replaceChildren()
        if (w) {
          const wIco = iconEl(w, wl(w), iconH(w, 22, 18))
          if (wIco) lr.wc.appendChild(wIco)
          else lr.wc.appendChild(el('span', 'rr-wtxt', wl(w) || w))
        }
        lr.wc.title = w ? wl(w) : ''
      }
      // armor (+ helmet): the silhouette only - no number, and nothing at
      // zero armor (an empty armor_none icon just adds noise)
      const ar = runAt(p.ar, t)
      const armor = ar ? ar[1] : 0,
        helm = ar ? ar[2] : 0
      const ak = ar && alive && armor > 0 ? armorKey(armor, helm) + ':' + armor : ''
      if (lr.ak !== ak) {
        lr.ak = ak
        lr.ac.replaceChildren()
        lr.ac.title = ''
        if (ak) {
          const title = (lab.pt_armor || 'armor') + ' ' + armor + (helm ? ' + ' + (lab.pt_helmet || 'helmet') : '')
          const aIco = iconEl(armorKey(armor, helm), title, 16)
          lr.ac.title = title
          if (aIco) lr.ac.appendChild(aIco)
        }
      }
      // hp: the number; a dead player gets the skull instead
      if (!alive) {
        if (lr.hk !== 'dead') {
          lr.hk = 'dead'
          lr.hv = null
          lr.bw = 0
          // the skull of the icon set; the drawn one when the set is not installed
          lr.hc.replaceChildren(iconEl('skull', lab.dead || 'dead', 17) || svgSpan(ICO_SKULL, 'rr-pdead'))
          lr.hc.title = lab.dead || 'dead'
          lr.hc.className = 'rr-php dead'
          lr.barf.style.width = '0%'
        }
      } else {
        if (lr.hk !== 'hp') {
          lr.hk = 'hp'
          lr.hv = null
          lr.hc.className = 'rr-php'
        }
        const hv = hp == null ? '' : String(hp)
        if (lr.hv !== hv) {
          lr.hv = hv
          lr.hc.textContent = hv
          lr.hc.className = 'rr-php' + (hp != null && hp < 30 ? ' low' : '')
          lr.hc.title = (lab.pt_hp || 'hp') + ' ' + hv
        }
        const bw = hp == null ? 0 : Math.max(0, Math.min(100, hp))
        if (lr.bw !== bw) {
          lr.bw = bw
          lr.barf.style.width = bw + '%'
        }
      }
      // money (the gear value is not shown on the card)
      const mo = valAt(p.mo, t, null)
      if (lr.mv !== mo) {
        lr.mv = mo
        lr.mc.textContent = mo == null ? '' : money(mo)
        lr.mc.title = mo == null ? '' : (lab.pt_money_t || 'money') + ' ' + money(mo)
      }
      // utility: the grenades; the slot at the right end of that line holds the bomb
      // (T) or the defuse kit (CT) - so a CT line is never left with a hole
      const inv = alive ? (runAt(p.inv, t) || [0, []])[1] : []
      const kit = alive && valAt(p.kit, t, 0) === 1
      const defusing = alive && valAt(p.dg, t, 0) === 1
      const us = inv
        .filter((k) => GRENADES.indexOf(k) >= 0)
        .sort()
        .join(',')
      if (lr.us !== us) {
        lr.us = us
        lr.util.replaceChildren()
        const cnt = countKeys(inv)
        for (const g of GRENADES) {
          for (let n = 0; n < (cnt[g] || 0); n++) {
            const gIco = iconEl(g, wl(g), 16)
            if (gIco) lr.util.appendChild(gIco)
            else lr.util.append(el('span', 'rr-wtxt', wl(g) || g))
          }
        }
      }
      const carries = inv.indexOf('c4') >= 0 && w !== 'c4' // in hands it is the weapon
      const is = (carries ? 'c' : kit ? 'k' : '') + (defusing ? 'd' : '')
      if (lr.is !== is) {
        lr.is = is
        lr.ind.replaceChildren()
        lr.bc.replaceChildren()
        // the bomb and the kit in the colour of the other icons: a coloured one
        // vanishes on the team-coloured HP fill
        if (is.indexOf('c') >= 0) {
          const ic = iconEl('c4', lab.pt_bomb || 'carries the bomb', 16)
          if (ic) lr.bc.appendChild(ic)
        } else if (is.indexOf('k') >= 0) {
          const ic = iconEl('defuse', lab.pt_kit || 'defuse kit', 16)
          if (ic) lr.bc.appendChild(ic)
        }
        if (is.indexOf('d') >= 0) {
          const ic = iconEl('defuse', lab.pt_defusing || 'defusing', 14)
          if (ic) lr.ind.appendChild(ic)
        }
      }
      // blinded: the wash and the seconds
      const bl = alive ? blindAt(lr.pi, t) : null
      if (lr.bl !== !!bl) {
        lr.bl = !!bl
        lr.row.classList.toggle('blind', !!bl)
        lr.fws.parentNode.title = bl ? lab.pt_blind || 'flashed' : ''
      }
      if (bl) {
        const bk = Math.round(bl.k * 400) / 400,
          bs = bl.left.toFixed(1)
        if (lr.bk !== bk) {
          lr.bk = bk
          lr.fwi.style.setProperty('--k', String(bk))
        }
        if (lr.bs !== bs) {
          lr.bs = bs
          lr.fws.textContent = bs
        }
      }
      // live speed: just the digits and the unit, no label
      const v = alive ? speedAt(p, t) : null
      const sv = v == null ? '' : Math.round(v) + ' ' + (lab.u_s || 'u/s')
      if (lr.sv !== sv) {
        lr.sv = sv
        lr.spv.textContent = sv
      }
      const sm = sums[p.side]
      if (sm) {
        sm.n += 1
        if (mo != null) {
          sm.mo += mo
          sm.mon = true
        }
      }
    }
    for (const side in sideHeads) {
      const h = sideHeads[side]
      const sm = sums[side]
      const mon = sm && sm.mon
      const lt = (side === 'CT' ? 'CT' : side === 'T' ? 'T' : side) + ' \u00B7 ' + (aliveBySide[side] || 0)
      if (h.lv !== lt) {
        h.lv = lt
        h.l.textContent = lt
      }
      const mt = mon ? money(sm.mo) : ''
      if (h.mv !== mt) {
        h.mv = mt
        h.m.textContent = mt
        h.m.title = mon ? (lab.pt_money_t || 'money') + ' ' + mt : ''
      }
    }
  }
  // the player under the pointer (his card or his marker): the same one is
  // ringed on the map and outlined in the list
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

  // ---------- key lanes: what each duelist held, on the chart's time axis -------------------------------
  // One lane per key under the speed chart, so a counter-strafe (A let go, D
  // tapped) or a spray reads against the speed line and the first shot.
  // Groups: movement, body, mouse; WASD and Fire always shown (the two
  // columns keep the same lanes, so they line up side by side).
  const KEY_GROUP = { FORWARD: 0, LEFT: 0, BACK: 0, RIGHT: 0, WALK: 1, DUCK: 1, JUMP: 1, RIGHTCLICK: 2, FIRE: 2, RELOAD: 2 }
  const KEY_ALWAYS = { FORWARD: 1, LEFT: 1, BACK: 1, RIGHT: 1, FIRE: 1 }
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
  const fmt1 = (v) => (v == null ? '\u2014' : String(v))
  function buildDuelPanel() {
    duelWrap.replaceChildren()
    dp = null
    const z = duelAt(sel)
    if (!z) {
      duelWrap.classList.add('hid')
      return
    }
    dp = { sel: sel, cols: [], lanes: duelLanes(z, [z.ki, z.vi]) }
    const tel = z.tel || null
    const sides = [
      { who: 'k', pi: z.ki, name: z.kn, role: lab.role_killer || 'killer', sp: z.ksp, er: z.ker, sh: z.ksh, ft: z.kft },
      { who: 'v', pi: z.vi, name: z.vn, role: lab.role_victim || 'victim', sp: z.vsp, er: z.ver, sh: z.vsh, ft: z.vft },
    ]
    // one speed scale for both charts, so the two duelists are comparable
    let vmax = Math.max(250, THR != null ? THR * 3 : 0)
    if (tel) for (const w of ['k', 'v']) for (const v of tel[w].sp) if (v != null && v > vmax) vmax = v
    vmax = Math.ceil(vmax / 50) * 50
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
    const cols = el('div', 'rr-dpc')
    duelWrap.appendChild(cols)
    for (const sd of sides) {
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
          if (playing) setPlaying(false)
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
      cols.appendChild(col)
      dp.cols.push({ side: sd, live: live, cv: cv, cx: cx, vmax: vmax, p: p })
    }
    // legend of the chart lines
    if (tel) {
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
  const ERR_MAX = 30
  function drawDuelPanel() {
    if (!dp) return
    const z = duelAt(dp.sel)
    if (!z) return
    const tel = z.tel || null
    for (const c of dp.cols) {
      const who = c.side.who
      // live numbers at the playhead (from the telemetry of the duel)
      const sp = telAt(tel, who, 'sp', t),
        tn = telAt(tel, who, 'tn', t),
        er = telAt(tel, who, 'er', t)
      c.live.sp.textContent = sp == null ? '\u2014' : sp + ' ' + (lab.u_s || 'u/s')
      c.live.tn.textContent = tn == null ? '\u2014' : tn + '\u00B0/s'
      c.live.er.textContent = er == null ? '\u2014' : er + '\u00B0'
      if (!c.cx || !tel) continue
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
      const line = (arr, yf, col) => {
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
      line(tel[who].er, yEr, C.acc)
      line(tel[who].sp, ySp, C.text)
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
      const xp = xOf(t)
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
      jNow = sampleIdx(t)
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

  // ---------- radar geometry + zoom / pan --------------------------------------------------------------------
  const DPR = () => Math.max(1, window.devicePixelRatio || 1)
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
    lastAbove = -1,
    lastUnder = -1
  // below this width of the whole player everything but the panels gets smaller
  // (fonts, the controls, the timeline, the round chips) and the panels narrower:
  // they stay beside the map; only a phone-sized player stacks them under it
  const CMP_W = 1100
  const NARROW_W = 600

  // how far the player starts from the top of the page (not of the viewport: a
  // scrolled page must not give a taller map)
  function aboveOf() {
    const top = box.getBoundingClientRect().top + (window.scrollY || 0)
    return Math.max(0, Math.min(400, top))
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
    W = Math.max(240, r.width)
    lastW = W
    // the map as high as the screen allows: what is left of the viewport after
    // the page header above the player and the rest of the player (controls,
    // timeline, rounds) under the map - play / round / duel stay on screen
    // without scrolling; never under 360 and never over 900
    const vh = window.innerHeight || 900
    lastVH = vh
    const narrow = box.classList.contains('narrow')
    const under = ctl.offsetHeight + tl.offsetHeight + roundsEl.offsetHeight || 200
    const above = aboveOf()
    lastAbove = above
    lastUnder = under
    const cap = Math.max(360, Math.min(900, vh - under - above - 40))
    const cmp = box.classList.contains('cmp')
    H = Math.max(300, Math.min(cap, Math.round(W * (narrow ? 0.85 : cmp ? 0.75 : 0.62))))
    // full screen: everything the controls leave
    clearClock()
    if (isFull()) H = Math.max(300, vh - ctl.offsetHeight - tl.offsetHeight - roundsEl.offsetHeight - 24)
    applyDensity(pickDensity())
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
  function weaponAt(p, tick) {
    if (!p.w || !p.w.length) return ''
    let w = p.w[0][1]
    for (const ch of p.w) {
      if (ch[0] <= tick) w = ch[1]
      else break
    }
    return w || ''
  }
  // horizontal speed (u/s) from the positions around the playhead: a delta
  // over +-2 samples (~0.2 s) smooths the one-unit rounding of the positions,
  // and the shown value snaps to 5 u/s - the number holds still instead of
  // flickering with every sample. null for a dead player, a teleport or a
  // sample outside the round
  function speedAt(p, tick) {
    const n = p.x.length
    if (n < 3) return null
    const i = Math.max(0, Math.min(n - 1, Math.round((tick - d.t0) / d.step)))
    const a = Math.max(0, i - 2),
      b = Math.min(n - 1, i + 2)
    if (b === a || p.x[a] == null || p.x[b] == null || p.y[a] == null || p.y[b] == null) return null
    if (p.al && !p.al[i]) return null
    const v = Math.hypot(p.x[b] - p.x[a], p.y[b] - p.y[a]) / (((b - a) * d.step) / d.tr)
    return v > 600 ? null : Math.round(v / 5) * 5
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
  const ICON_PAD = 4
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

  // a rounded rect path (the name plate of a player on the map)
  function roundRect(c, x, y, w, h, r) {
    c.beginPath()
    c.moveTo(x + r, y)
    c.arcTo(x + w, y, x + w, y + h, r)
    c.arcTo(x + w, y + h, x, y + h, r)
    c.arcTo(x, y + h, x, y, r)
    c.arcTo(x, y, x + w, y, r)
    c.closePath()
  }

  // ---------- grenades: the flights, then what they did where they landed --------
  // Every grenade is in the colour of its thrower's side (as his tracers), with the
  // kill-feed icon of the kind on it: a smoke or a fire shows its icon in the
  // middle of the area for as long as it lasts, a flying grenade is its icon.
  const ND = d.nades || { fly: [], fx: [] }
  const nadeCol = (pi) => sideCol(sideOf(pi))
  // the icon of a kind; the fire of a CT is an incendiary
  const NADE_IC = { flash: 'flashbang', smoke: 'smokegrenade', he: 'hegrenade', molotov: 'molotov', decoy: 'decoy' }
  const nadeIcon = (kind, pi) => {
    if (kind === 'fire' || kind === 'molotov') return sideOf(pi) === 'CT' && IC.incgrenade ? 'incgrenade' : 'molotov'
    return NADE_IC[kind]
  }
  // world units: the smoke cloud, the area a fire covers (it spreads unevenly: a
  // disc is the usual picture), how far an HE reaches and a flash's pop
  const NADE_R = { smoke: 144, fire: 120, he: 220, flash: 90, decoy: 28 }
  const NADE_TRAIL_S = 0.8 // the line behind a flying grenade
  // a grenade of a hidden player (the eye) is hidden with him
  const nadeShown = (pi) => pi < 0 || visible(P[pi])
  const pxLen = (lvl, x, y, r) => Math.abs(toPx(lvl, x + r, y)[0] - toPx(lvl, x, y)[0])
  const disc = (q, r) => {
    ctx.beginPath()
    ctx.arc(q[0], q[1], Math.max(1, r), 0, 2 * Math.PI)
  }
  // the icon on the map: big enough to read, never wider than the area it marks
  const nadeIconH = (R) => Math.round(Math.max(16, Math.min(26, 1.1 * R)))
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
      if (t < a || t > b || !nadeShown(pi)) continue
      const q = toPx(f[6], f[4], f[5])
      const R = pxLen(f[6], f[4], f[5], NADE_R[kind] || 60)
      const col = nadeCol(pi)
      const age = (t - a) / d.tr,
        left = (b - t) / d.tr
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
        k = (t - a) / Math.max(1, b - a)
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
      if (n < 2 || t < ts[0] || t > ts[n - 1] || !nadeShown(pi)) continue
      let i = 0
      while (i < n - 2 && ts[i + 1] <= t) i++
      const u = Math.min(1, (t - ts[i]) / Math.max(1, ts[i + 1] - ts[i]))
      const lvl = (j) => (Array.isArray(lv) ? lv[j] : lv) || 0
      const col = nadeCol(pi)
      const now = toPx(lvl(i), xs[i] + (xs[i + 1] - xs[i]) * u, ys[i] + (ys[i + 1] - ys[i]) * u)
      const from = t - NADE_TRAIL_S * d.tr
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

  function drawPlayers() {
    const R0 = Math.max(6.5, Math.min(8, H / 85))
    ctx.textAlign = 'center'
    marks = []
    const z = duelAt(sel)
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
    // the second pass, over every marker: the weapon and the bomb on one row
    // under it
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
    // the names last, over everything. Their places do not depend on what is
    // hovered: the living first, a dead one's name (hover only) gives way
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
  // the markers of the current frame, for the hover (hoverAt)
  let marks = []
  const PLATE_H = 17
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
  const mark = (cls, col, text) => {
    const s = el('span')
    const i = el('i', cls)
    i.style.background = col
    s.append(i, ' ' + text)
    return s
  }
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
  const RT = typeof d.rt === 'number' && d.rt > 0 ? d.rt : null
  const C4_S = 40 // mp_c4timer: the same in every official mode
  const PLANT_S = 3.2 // arming the bomb, when the demo does not show it ended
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
  const secTxt = (x) => (x < 10 ? Math.max(0, x).toFixed(1) : fmtT(x))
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
      if (a > t) continue
      const p = pi >= 0 ? P[pi] : null
      const need = p && valAt(p.kit, a, 0) === 1 ? 5 : 10
      if (defT != null && t >= defT) return null
      // still on it: the defusing flag when the demo has it, else the time it takes
      const on = p && p.dg ? valAt(p.dg, t, 0) === 1 : (t - a) / d.tr <= need
      return on && (t - a) / d.tr <= need + 0.5 ? [a, pi, need] : null
    }
    return null
  }
  // the plant going on at t: [start tick, player index, seconds it takes] or null.
  // One that ended in the plant takes as long as it did; one given up ends when
  // he dies or puts the bomb away
  function plantingAt() {
    if (plantT != null && t >= plantT) return null
    for (let i = plantStarts.length - 1; i >= 0; i--) {
      const a = plantStarts[i][0],
        pi = plantStarts[i][2]
      if (a > t) continue
      const done = plantT != null && plantT >= a && (plantT - a) / d.tr <= 6
      const need = done ? (plantT - a) / d.tr : PLANT_S
      if ((t - a) / d.tr > need) return null
      const p = pi >= 0 ? P[pi] : null
      if (p && !done) {
        const s = state(p, t)
        if ((s && !s.al) || (p.w && p.w.length && weaponAt(p, t) !== 'c4')) return null
      }
      return [a, pi, need]
    }
    return null
  }
  function updateHud() {
    const ended = d.out && d.out.end != null && t >= d.out.end
    let key = null,
      txt = '',
      sub = '',
      col = '',
      frac = -1,
      barCol = ''
    if (defT != null && t >= defT) {
      // defused: how much time the bomb had left
      key = 'defuse'
      txt = blowT != null ? secTxt((blowT - defT) / d.tr) : ''
      col = C.ct
    } else if (boomT != null && t >= boomT) {
      key = 'bomb_explode'
      txt = ''
      col = C.bad
    } else if (plantT != null && t >= plantT && blowT != null) {
      const left = (blowT - t) / d.tr
      key = 'bomb'
      txt = secTxt(left)
      col = C.bad
      frac = left / Math.max(1, (blowT - plantT) / d.tr)
      barCol = C.bad
    } else if (t < (d.start != null ? d.start : T0)) {
      txt = fmtT(((d.start != null ? d.start : T0) - t) / d.tr + 0.999)
      col = C.text2
    } else if (RT) {
      const left = RT - (Math.min(t, ended ? d.out.end : t) - T0) / d.tr
      txt = fmtT(Math.max(0, left) + 0.999)
      col = left <= 10 ? C.bad : ''
    } else {
      txt = fmtT((t - T0) / d.tr)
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
    const df = !pl && plantT != null && t >= plantT && (blowT == null || t < blowT) ? defuseAt() : null
    const row = pl || df
    hudDef.hidden = !row
    hudDef.classList.toggle('pl', !!pl)
    if (row) {
      const [a, pi, need] = row
      const left = need - (t - a) / d.tr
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
    if (plantT == null || t < plantT || !bombPos()) return
    const b = bombAt,
      q = toPx(b.lvl, b.x, b.y)
    if (boomT != null && t >= boomT) {
      // the blast: a red flash going out, then the mark of it
      const k = Math.min(1, (t - boomT) / (1.2 * d.tr))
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
    if (defT != null && t >= defT) {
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
    const left = blowT != null ? Math.max(0, (blowT - t) / d.tr) : C4_S
    const per = left > 20 ? 1 : left > 10 ? 0.5 : left > 5 ? 0.3 : 0.15
    const ph = (((t - plantT) / d.tr) % per) / per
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
  buildRounds()
  layout()
  buildLeft()
  buildCards()
  sync()
  draw()
  if (isFull()) onFull()
  const slide = requestAnimationFrame(() => requestAnimationFrame(() => left.classList.add('slide')))
  disposers.push(() => cancelAnimationFrame(slide))
  // re-layout only on a real width change: the canvas height itself depends
  // on W, and reacting to our own height edits would loop the observer
  if (typeof ResizeObserver !== 'undefined') {
    const ro = new ResizeObserver(() => {
      const bw = box.getBoundingClientRect().width,
        w = wrap.getBoundingClientRect().width
      if (Math.abs(bw - lastBW) < 1 && Math.abs(w - lastW) < 1) return
      layout()
      draw()
    })
    ro.observe(box)
    ro.observe(wrap)
    disposers.push(() => ro.disconnect())
  }
  // The page above the player changes height after it mounted: the loading bar and
  // the previous view's leftovers go away when the run ends, which moves the player
  // up. Measured with them, the map was short and the player cards dropped to their
  // one-line density (no kills / deaths, money, utility) for good. The page's own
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
  return cleanup
}
