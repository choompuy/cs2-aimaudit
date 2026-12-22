// Weapon and event icons drawn on the canvas, tinted and cached.
import { DPR, ICON_PAD } from './constants.js'
import { rgba } from './helpers.js'

export function createCanvasIcons({ C, IC, ctx, draw }) {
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

  return { drawIcon }
}
