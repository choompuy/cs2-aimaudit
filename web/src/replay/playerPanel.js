// The team lists beside the map: one live row per player.
import { GRENADES, SVG_O, armorKey, countKeys, money, runAt, setEye, sideCls, svgSpan, valAt, weaponAt } from './constants.js'
import { el } from './helpers.js'

// `live` reads the player state that changes while it runs: t
export function createPlayerPanel({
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
  live,
}) {
  const ICO_KILLS = SVG_O + '<circle cx="12" cy="12" r="9"/><path d="M22 12h-4M6 12H2M12 6V2M12 22v-4"/></svg>'
  const ICO_SKULL =
    SVG_O +
    '<path d="m12.5 17-.5-1-.5 1h1z"/><path d="M15 22a1 1 0 0 0 1-1v-1a2 2 0 0 0 1.56-3.25 8 8 0 1 0-11.12 0A2 2 0 0 0 8 20v1a1 1 0 0 0 1 1z"/><circle cx="15" cy="12" r="1"/><circle cx="9" cy="12" r="1"/></svg>'
  const lrows = []
  const sideHeads = {} // side -> the count span of its group header
  let masterEye = null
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
  function buildLeftHeader() {
    const head = el('div', 'rr-lh')
    // collapse button on the left, label on the right
    const colL = el('button', 'rr-eye rr-col', '\u2013')
    colL.type = 'button'
    colL.title = lab.players_hide || 'hide'
    colL.setAttribute('aria-label', colL.title)
    colL.addEventListener('click', () => {
      S.panel = false
      applyPanel()
      togglePanelButton(colL, false, true)
      togglePanelButton(ptab, false, true)
      layout()
      draw()
    })
    colL.classList.add('rr-col-left')
    head.appendChild(colL)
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
    left.appendChild(head)
  }

  // a group per side (a column of its own in the stacked layout); the players
  // inside are sorted by nickname
  function buildSideGroup(side) {
    const grp = el('div', 'rr-pg ' + sideCls(side))
    const th2 = el('div', 'rr-th ' + sideCls(side))
    const cntEl = el('span', null, (side === 'CT' ? 'CT' : side === 'T' ? 'T' : '?') + ' \u00B7 0')
    const cashEl = el('span', 'rr-th-m', '')
    th2.append(cntEl, cashEl)
    sideHeads[side] = { l: cntEl, m: cashEl }
    grp.appendChild(th2)
    left.appendChild(grp)
    return grp
  }

  // one player's card, appended to its side's group; EVERY element is a slot of a fixed size
  function buildPlayerRow(p, pi, grp) {
    // a spectator-style card, no photo. EVERY element below is a slot of a
    // fixed size that exists whether it holds an icon or not, so nothing
    // moves when an icon appears or goes away (see roundrep.css):
    //   name   | weapon armor HP
    //   K/D money | grenades+kit bomb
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
      L2 = lineOf('rr-pl2')
    L1.l.append(nameCell)
    // armor sits right before the HP number
    L1.r.append(wc, ac, hc)
    const kdLine = el('span', 'rr-pkd')
    const kk = kdCell(ICO_KILLS, 'rr-pkk', lab.pt_kills || 'Kills')
    const dk = kdCell(ICO_SKULL, 'rr-pdk', lab.pt_deaths || 'Deaths', 'skull')
    kdLine.append(kk.w, dk.w)
    const util = el('span', 'rr-putil')
    const bc = el('span', 'rr-pbm', '')
    // utility, then the bomb at the same spot at the right end
    L2.r.append(util, bc)
    const mc = el('span', 'rr-pm', '')
    L2.l.append(kdLine, mc)
    const lines = el('div', 'rr-pl')
    lines.append(L1.ln, L2.ln)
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
      util: util,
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
      l1r: L1.r,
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
    })
  }

  function buildLeft() {
    left.replaceChildren()
    lrows.length = 0
    for (const k in sideHeads) delete sideHeads[k]
    buildLeftHeader()
    let lastSide = null,
      grp = null
    P.forEach((p, pi) => {
      if (grp === null || p.side !== lastSide) {
        lastSide = p.side
        grp = buildSideGroup(p.side)
      }
      buildPlayerRow(p, pi, grp)
    })
    applyHidden()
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
  // match kills / deaths LIVE: what was before the round + the round's own
  // events up to the playhead (an enemy kill counts, a team kill / suicide not)
  function kdLiveAt() {
    const kdLive = P.map((p) => [(p.kd || [0, 0])[0], (p.kd || [0, 0])[1]])
    for (const k of d.kills) {
      if (k[0] > live.t) continue
      const ki = k[1],
        vi = k[2]
      if (vi >= 0 && kdLive[vi]) kdLive[vi][1] += 1
      if (ki >= 0 && vi >= 0 && ki !== vi && kdLive[ki] && P[ki].side !== P[vi].side) kdLive[ki][0] += 1
    }
    return kdLive
  }

  // Every updateLeft helper below runs on EVERY frame while playing: each write is
  // guarded by the value it last wrote, so a frame that changes nothing touches no
  // DOM (no style recalculation, no layout).
  function updateKd(lr, kd) {
    if (lr.kv !== kd[0]) {
      lr.kv = kd[0]
      lr.kn.textContent = String(kd[0])
    }
    if (lr.dv !== kd[1]) {
      lr.dv = kd[1]
      lr.dn.textContent = String(kd[1])
    }
  }

  // weapon in hands: icon with the localized tooltip, plain text without icons
  function updateWeapon(lr, p, alive) {
    const w = alive ? weaponAt(p, live.t) : ''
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
    return w
  }

  // armor (+ helmet): the silhouette only - no number, and nothing at
  // zero armor (an empty armor_none icon just adds noise)
  function updateArmor(lr, p, alive) {
    const ar = runAt(p.ar, live.t)
    const armor = ar ? ar[1] : 0,
      helm = ar ? ar[2] : 0
    const ak = ar && alive && armor > 0 ? armorKey(armor, helm) + ':' + armor : ''
    if (lr.ak === ak) return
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
  function updateHp(lr, s, alive) {
    const hp = s && s.hp != null ? s.hp : null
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
      return
    }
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
  function updateMoney(lr, p) {
    const mo = valAt(p.mo, live.t, null)
    if (lr.mv !== mo) {
      lr.mv = mo
      lr.mc.textContent = mo == null ? '' : money(mo)
      lr.mc.title = mo == null ? '' : (lab.pt_money_t || 'money') + ' ' + money(mo)
    }
    return mo
  }

  // utility: the grenades; the slot at the right end of that line holds the bomb
  // (T) or the defuse kit (CT) - so a CT line is never left with a hole
  function updateUtility(lr, p, alive, w) {
    const inv = alive ? (runAt(p.inv, live.t) || [0, []])[1] : []
    const kit = alive && valAt(p.kit, live.t, 0) === 1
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
    const is = carries ? 'c' : kit ? 'k' : ''
    if (lr.is !== is) {
      lr.is = is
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
    }
  }

  // blinded: the wash and the seconds
  function updateBlind(lr, alive) {
    const bl = alive ? blindAt(lr.pi, live.t) : null
    if (lr.bl !== !!bl) {
      lr.bl = !!bl
      lr.row.classList.toggle('blind', !!bl)
      lr.fws.parentNode.title = bl ? lab.pt_blind || 'flashed' : ''
    }
    if (!bl) return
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

  function updateSideHeads(sums, aliveBySide) {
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

  function updateLeft() {
    const sums = { CT: { mo: 0, n: 0, mon: false }, T: { mo: 0, n: 0, mon: false } }
    const aliveBySide = {}
    const kdLive = kdLiveAt()
    for (const lr of lrows) {
      const p = lr.p
      const s = state(p, live.t)
      const alive = s ? s.al : false
      aliveBySide[p.side] = (aliveBySide[p.side] || 0) + (alive ? 1 : 0)
      if (lr.dd !== !alive) {
        lr.dd = !alive
        lr.row.classList.toggle('dead', !alive)
      }
      updateKd(lr, kdLive[lr.pi])
      const w = updateWeapon(lr, p, alive)
      updateArmor(lr, p, alive)
      updateHp(lr, s, alive)
      const mo = updateMoney(lr, p)
      updateUtility(lr, p, alive, w)
      updateBlind(lr, alive)
      const sm = sums[p.side]
      if (sm) {
        sm.n += 1
        if (mo != null) {
          sm.mo += mo
          sm.mon = true
        }
      }
    }
    updateSideHeads(sums, aliveBySide)
  }
  // the player under the pointer (his card or his marker): the same one is
  // ringed on the map and outlined in the list

  return { buildLeft, lrows, updateLeft }
}
