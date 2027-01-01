// The full screen button: the host element, or a window-filling popover.

export function createFullScreen({ box, disposers, draw, lab, layout, sbtn, setBtnIcon }) {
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
    setBtnIcon(fullBtn, on ? 'unfull' : 'full')
    fullBtn.title = on ? lab.full_exit || 'exit full screen' : lab.full || 'full screen'
    fullBtn.setAttribute('aria-label', fullBtn.title)
    layout()
    draw()
  }
  document.addEventListener('fullscreenchange', onFull)
  disposers.push(() => document.removeEventListener('fullscreenchange', onFull))

  return { fullBtn, isFull, onFull, toggleFull }
}
