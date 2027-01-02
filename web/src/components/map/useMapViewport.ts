import { type MouseEvent as ReactMouseEvent, type PointerEvent as ReactPointerEvent, useEffect, useRef, useState } from 'react'

/** Zoom and pan of the radar square: wheel zooms around the centre, drag pans
 *  once zoomed in. Shared by the match map tab and the per-map page.
 *  The drag only captures the pointer after a few pixels of movement, so a
 *  plain click on a marker still reaches it; a real drag suppresses the click. */
export function useMapViewport(radarSize: number) {
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const frame = useRef<HTMLDivElement>(null)
  const drag = useRef<{ id: number; x: number; y: number; px: number; py: number; moved: boolean } | null>(null)
  const suppressClick = useRef(false)

  useEffect(() => {
    const el = frame.current
    if (!el) return
    const wheel = (event: WheelEvent) => {
      event.preventDefault()
      setZoom((z) => Math.max(1, Math.min(4, z * (event.deltaY < 0 ? 1.2 : 1 / 1.2))))
    }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => el.removeEventListener('wheel', wheel)
  }, [])

  const size = radarSize / zoom
  const limit = (v: number) => Math.max(-(radarSize - size) / 2, Math.min((radarSize - size) / 2, v))
  const viewBox = `${(radarSize - size) / 2 + limit(pan.x)} ${(radarSize - size) / 2 + limit(pan.y)} ${size} ${size}`

  const zoomBy = (factor: number) => {
    setZoom((z) => Math.max(1, Math.min(4, z * factor)))
  }
  const reset = () => {
    setZoom(1)
    setPan({ x: 0, y: 0 })
  }

  const onPointerDown = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (zoom <= 1 || event.button !== 0) return
    drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY, px: pan.x, py: pan.y, moved: false }
  }
  const onPointerMove = (event: ReactPointerEvent<SVGSVGElement>) => {
    const current = drag.current
    if (!current || event.pointerId !== current.id) return
    const dx = event.clientX - current.x
    const dy = event.clientY - current.y
    if (!current.moved) {
      if (Math.hypot(dx, dy) < 3) return
      current.moved = true
      suppressClick.current = true
      event.currentTarget.setPointerCapture(event.pointerId)
    }
    const scale = size / event.currentTarget.getBoundingClientRect().width
    setPan({
      x: limit(current.px - dx * scale),
      y: limit(current.py - dy * scale),
    })
  }
  const onPointerUp = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (drag.current?.id !== event.pointerId) return
    drag.current = null
    // the click of a finished drag is dispatched right after pointerup; clear
    // the flag on the next tick so a click that never comes cannot eat a later one
    if (suppressClick.current) setTimeout(() => (suppressClick.current = false), 0)
  }
  const onPointerLeave = () => {
    if (drag.current && !drag.current.moved) drag.current = null
  }
  const onClickCapture = (event: ReactMouseEvent<SVGSVGElement>) => {
    if (!suppressClick.current) return
    suppressClick.current = false
    event.stopPropagation()
    event.preventDefault()
  }

  return {
    frame,
    zoom,
    viewBox,
    zoomBy,
    reset,
    svgProps: { onPointerDown, onPointerMove, onPointerUp, onPointerCancel: onPointerUp, onPointerLeave, onClickCapture },
  }
}
