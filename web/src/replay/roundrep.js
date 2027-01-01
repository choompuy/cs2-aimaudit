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
  WHY_REASONS,
  SPEEDS,
  sideCls,
  spdTxt,
  runAt,
  valAt,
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
import { createFullScreen } from './fullScreen.js'
import { createSpeedMenu } from './speedMenu.js'
import { createMapView } from './mapView.js'
import { createTimeline } from './timeline.js'
import { createMarkers } from './markers.js'
import { createCanvasIcons } from './canvasIcons.js'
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
    if (WHY_REASONS.has(why)) return why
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
    // very wide or flat art (a dash, a long arrow) keeps a sane box: the
    // mask letterboxes inside it instead of spilling over the button
    const ar = m && m[1] && m[2] ? Math.min(Math.max(m[1] / m[2], 0.5), 2) : 1
    s.style.setProperty('--ar', String(ar))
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
  const ptab = el('button', 'rr-tab rr-tab-l')
  const dtab = el('button', 'rr-tab rr-tab-r')
  const tabIc = (b, key) => {
    const ic = iconEl(key, null, 12)
    if (ic) {
      ic.style.setProperty('--ar', '1')
      b.append(ic)
    } else b.textContent = '+'
  }
  tabIc(ptab, 'plus2')
  tabIc(dtab, 'plus2')
  for (const tb of [ptab, dtab]) tb.type = 'button'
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

  // transport glyphs are the game's own icons (d.icons); the inline SVGs are
  // the fallback for a session where they are not installed
  const ICO = {
    play: 'play',
    pause: 'pause',
    start: 'back',
    prev: 'double_arrows',
    next: 'double_arrows',
    dprev: 'expand',
    dnext: 'expand',
    exit: 'exit',
    reset: 'undo',
    full: 'expand_video',
    unfull: 'shrink_video',
  }
  // expand points down in the game; the duel steppers need arrows, so it is
  // turned: next -> right, prev -> left
  const ICO_TFX = { next: 'x', dprev: 90, dnext: -90 }
  const icoBtn = (key, tfx, h) => {
    const ic = iconEl(key, null, h || 16)
    if (ic) {
      if (tfx === 'x') ic.classList.add('rr-flip')
      else if (tfx === 'y') ic.classList.add('rr-flip-y')
      else if (typeof tfx === 'number') ic.style.transform = 'rotate(' + tfx + 'deg)'
    }
    return ic
  }
  const setBtnIcon = (b, ch, h) => {
    b.replaceChildren()
    const ic = ICO[ch] ? icoBtn(ICO[ch], ICO_TFX[ch], h) : null
    if (ic) {
      b.classList.add('ic')
      b.append(ic)
    } else {
      b.classList.remove('ic')
      b.textContent = ch
    }
  }
  const sbtn = (cls, ch, title, fn) => {
    const b = btn('rr-sbtn ' + (cls || ''), ICO[ch] ? null : ch, title, fn)
    setBtnIcon(b, ch)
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
  const dPrev = sbtn('', 'dprev', lab.duel_prev || 'previous duel', () => jumpDuel(-1))
  const dNext = sbtn('', 'dnext', lab.duel_next || 'next duel', () => jumpDuel(1))
  const exitBtn = sbtn('exit', 'exit', lab.exit || 'exit duel', () => exitDuel())

  // speed: ONE button showing the current speed; a menu with 0.1x..4x opens on
  // hover (mouse) or on click / tap / Enter (touch, keyboard), Escape closes it
  const { spdBtn, spdItems, spdWrap, stepSpeed } = createSpeedMenu({
    S,
    disposers,
    sync,
    live: {
      get speed() {
        return speed
      },
      set speed(value) {
        speed = value
      },
    },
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
  const { fullBtn, isFull, onFull, toggleFull } = createFullScreen({
    box,
    disposers,
    draw,
    lab,
    layout: () => layout(),
    sbtn,
    setBtnIcon,
  })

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

  const { buildRounds, clearClock, dimA, dimB, fill, pct, ph, seek, segs, sideOf, track } = createTimeline({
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
    live: {
      get W() {
        return mapViewApi.W
      },
      get playing() {
        return playing
      },
      get scrubbing() {
        return scrubbing
      },
      set scrubbing(value) {
        scrubbing = value
      },
      get t() {
        return t
      },
      set t(value) {
        t = value
      },
    },
  })

  // ---------- right: EVERY duel of the round ---------------------------------------------------
  const cardEls = []
  function buildCards() {
    right.replaceChildren()
    const rh = el('div', 'rr-rh')
    rh.appendChild(el('span', 'rr-lt', (lab.duels || 'duels') + (d.duels.length ? ' \u00B7 ' + d.duels.length : '')))
    // the panel's own collapse button (the transport toggle brings it back)
    const colR = el('button', 'rr-eye rr-col')
    const colRIc = iconEl('round_hash', null, 11)
    if (colRIc) {
      colRIc.style.setProperty('--ar', '1')
      colR.append(colRIc)
    } else colR.textContent = '–'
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
      if (z.hs) {
        const hsIco = iconEl('headshot', lab.hs || 'HS', 16)
        if (hsIco) meta.appendChild(hsIco)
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
    layout: () => layout(), // the map view is created further down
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
  // What is drawn of a radar image is a border-cropped copy at the same
  // brightness(0.72) as the match map tab; bounds[i] is where the art really
  // is (the images have wide empty margins): the map is fitted by it.
  const mapViewApi = createMapView({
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
    // the clock HUD is created further down
    live: {
      get hud() {
        return hud
      },
    },
  })
  const { aboveOf, layout, lvl, panels, resetView, toPx, toned } = mapViewApi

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
    if (!mapViewApi.pan) {
      for (const c of markersApi.marks) {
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
  const { drawIcon } = createCanvasIcons({ C, IC, ctx, draw })

  function drawBg() {
    ctx.clearRect(0, 0, mapViewApi.W, mapViewApi.H)
    ctx.fillStyle = C.bg || 'transparent'
    ctx.fillRect(0, 0, mapViewApi.W, mapViewApi.H)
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

  const markersApi = createMarkers({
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
    live: {
      get H() {
        return mapViewApi.H
      },
      get hov() {
        return hov
      },
      get sel() {
        return sel
      },
      get t() {
        return t
      },
    },
  })
  const { drawImpacts, drawPlayers, drawTracers } = markersApi

  // ---------- legend + howto ------------------------------------------------------------------------------------------------
  const leg = el('div', 'rr-legend')
  // a grenade in the legend: its icon (the colour is the thrower's side)
  const nadeLeg = (k) => {
    const s = el('span')
    const ic = iconEl(NADE_IC[k], lab['n_' + k] || k, 14, C.text2)
    s.append(...(ic ? [ic] : []), document.createTextNode((ic ? ' ' : '') + (lab['n_' + k] || k)))
    return s
  }
  const deadLeg = el('span')
  const dIco = iconEl('skull', lab.dead || 'dead', 14)
  deadLeg.append(...(dIco ? [dIco] : []), document.createTextNode((dIco ? ' ' : '') + (lab.dead || 'dead')))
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
    setBtnIcon(playBtn, playing ? 'pause' : 'play', 20)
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
      if (Math.abs(bw - mapViewApi.lastBW) < 1 && Math.abs(cw - mapViewApi.lastW) < 1 && Math.abs(ch - mapViewApi.lastWH) < 1) return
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
        if (Math.abs(aboveOf() - mapViewApi.lastAbove) < 1 && Math.abs(under - mapViewApi.lastUnder) < 1) return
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
      if ((window.innerHeight || 900) === mapViewApi.lastVH && Math.abs(bw - mapViewApi.lastBW) < 1) return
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
