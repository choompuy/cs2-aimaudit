// DOM and colour helpers of the 2D replay renderer (roundrep.js).
export const el = (tag, cls, text) => {
  const n = document.createElement(tag)
  if (cls) n.className = cls
  if (text != null) n.textContent = text
  return n
}

export const btn = (cls, text, title, fn) => {
  const b = el('button', cls, text)
  b.type = 'button'
  if (title) {
    b.title = title
    b.setAttribute('aria-label', title)
  }
  b.addEventListener('click', fn)
  return b
}

const hexOf = (h) => {
  const v = parseInt(String(h || '').replace('#', ''), 16)
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255]
}

export const mixHex = (a, b, k) => {
  const p = hexOf(a),
    q = hexOf(b)
  return (
    '#' +
    p
      .map((v, i) =>
        Math.round(v * k + q[i] * (1 - k))
          .toString(16)
          .padStart(2, '0'),
      )
      .join('')
  )
}

export const rgba = (hex, a) => (/^#?[0-9a-f]{6}$/i.test(hex || '') ? 'rgba(' + hexOf(hex).join(',') + ',' + a + ')' : 'transparent')
