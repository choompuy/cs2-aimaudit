// Stateless constants and helpers of the 2D replay.
import { el } from './helpers.js'

export const fmtT = (sec) => {
  // before the freeze ends the clock is negative; a whole second shows once it is full
  if (sec < 0) return '-' + fmtT(Math.ceil(-sec))
  sec = Math.floor(sec + 1e-6)
  return Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0')
}
// the known round-end reasons / bomb event kinds (validity lookups; the
// badges themselves are icons only - no glyph fallback)
export const WHY_REASONS = new Set(['bomb', 'defuse', 'elim', 'time', 'surrender', 'hostage', 'draw'])
export const BOMB_KINDS = new Set(['plant', 'defuse', 'boom'])
// the icons of how a round ended / what the bomb did (ui/icons.py):
// silhouettes in the CS2 kill-feed style, delivered in d.icons (the whole set)
export const WHY_ICON = { bomb: 'bomb_explode', defuse: 'defuse', elim: 'skull', time: 'hourglass' }
export const BOMB_ICON = { plant: 'bomb', defuse: 'defuse', boom: 'bomb_explode' }
export const GRENADES = ['hegrenade', 'flashbang', 'smokegrenade', 'molotov', 'incgrenade', 'decoy']
// ---------- state ---------------------------------------------------------
export const SPEEDS = [0.1, 0.25, 0.5, 1, 2, 4]
export const sideCls = (side) => (side === 'CT' ? 'ct' : side === 'T' ? 't' : '')
export const spdTxt = (s) => s + 'x'
export const money = (v) => '$' + Math.round(v).toLocaleString('en-US').replace(/,/g, '\u2009')
// ---------- slowly changing state of a player: [[tick, ...value]] runs ----------------------
export function runAt(runs, tick) {
  if (!runs || !runs.length) return null
  let r = runs[0]
  for (const x of runs) {
    if (x[0] <= tick) r = x
    else break
  }
  return r
}
export const valAt = (runs, tick, dflt) => {
  const r = runAt(runs, tick)
  return r ? r[1] : dflt
}
export function armorKey(a, h) {
  if (h) return a > 50 ? 'armor_helmet' : 'armor_half_helmet'
  if (a <= 0) return 'armor_none'
  return a > 50 ? 'armor_full' : 'armor_half'
}
export const countKeys = (keys) => {
  const c = {}
  for (const k of keys) c[k] = (c[k] || 0) + 1
  return c
}
// ---------- controls --------------------------------------------------------------------
export const group = (cls, ...kids) => {
  const g = el('div', 'rr-grp ' + cls)
  g.append(...kids)
  return g
}
// ---------- left: players, one list sorted by nickname, an eye each -----------------------------
// the eyes are the game's own icons (enemyspotted / blind_kill), passed in as
// ready-made elements by the caller (iconEl of roundrep.js)
export function setEye(b, on, title, ic) {
  b.replaceChildren(...(ic ? [ic] : []))
  b.title = title
  b.setAttribute('aria-label', title)
  b.setAttribute('aria-pressed', on ? 'true' : 'false')
}
// ---------- key lanes: what each duelist held, on the chart's time axis -------------------------------
// One lane per key under the speed chart, so a counter-strafe (A let go, D
// tapped) or a spray reads against the speed line and the first shot.
// Groups: movement, body, mouse; WASD and Fire always shown (the two
// columns keep the same lanes, so they line up side by side).
export const KEY_GROUP = { FORWARD: 0, LEFT: 0, BACK: 0, RIGHT: 0, WALK: 1, DUCK: 1, JUMP: 1, RIGHTCLICK: 2, FIRE: 2, RELOAD: 2 }
export const KEY_ALWAYS = { FORWARD: 1, LEFT: 1, BACK: 1, RIGHT: 1, FIRE: 1 }
export const ERR_MAX = 30
// ---------- radar geometry + zoom / pan --------------------------------------------------------------------
export const DPR = () => Math.max(1, window.devicePixelRatio || 1)
// below this width of the whole player everything but the panels gets smaller
// (fonts, the controls, the timeline, the round chips) and the panels narrower:
// they stay beside the map; only a phone-sized player stacks them under it
export const CMP_W = 1100
export const NARROW_W = 600
export function weaponAt(p, tick) {
  if (!p.w || !p.w.length) return ''
  let w = p.w[0][1]
  for (const ch of p.w) {
    if (ch[0] <= tick) w = ch[1]
    else break
  }
  return w || ''
}
export const ICON_PAD = 4
// a rounded rect path (the name plate of a player on the map)
export function roundRect(c, x, y, w, h, r) {
  c.beginPath()
  c.moveTo(x + r, y)
  c.arcTo(x + w, y, x + w, y + h, r)
  c.arcTo(x + w, y + h, x, y + h, r)
  c.arcTo(x, y + h, x, y, r)
  c.arcTo(x, y, x + w, y, r)
  c.closePath()
}
// the icon of a kind; the fire of a CT is an incendiary
export const NADE_IC = { flash: 'flashbang', smoke: 'smokegrenade', he: 'hegrenade', molotov: 'molotov', decoy: 'decoy' }
// world units: the smoke cloud, the area a fire covers (it spreads unevenly: a
// disc is the usual picture), how far an HE reaches and a flash's pop
export const NADE_R = { smoke: 144, fire: 120, he: 220, flash: 90, decoy: 28 }
export const NADE_TRAIL_S = 0.8 // the line behind a flying grenade
// the icon on the map: big enough to read, never wider than the area it marks
export const nadeIconH = (R) => Math.round(Math.max(16, Math.min(26, 1.1 * R)))
export const PLATE_H = 17
export const mark = (cls, col, text) => {
  const s = el('span')
  const i = el('i', cls)
  i.style.background = col
  s.append(i, ' ' + text)
  return s
}
export const C4_S = 40 // mp_c4timer: the same in every official mode
export const PLANT_S = 3.2 // arming the bomb, when the demo does not show it ended
export const secTxt = (x) => (x < 10 ? Math.max(0, x).toFixed(1) : fmtT(x))
