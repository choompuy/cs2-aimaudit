// The playback speed button and its menu.
import { el } from './helpers.js'
import { SPEEDS, spdTxt } from './constants.js'

// `live` reads the player state that changes while it runs: speed
export function createSpeedMenu({ S, disposers, sync, live }) {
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
    live.speed = s
    S.speed = s
    sync()
  }
  const stepSpeed = (dir) => {
    const i = SPEEDS.indexOf(live.speed)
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

  return { spdBtn, spdItems, spdWrap, stepSpeed }
}
