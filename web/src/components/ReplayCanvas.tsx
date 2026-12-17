import { useEffect, useRef } from 'react'
// @ts-ignore — vanilla-JS renderer, it owns the canvas DOM.
import replayRenderer from '../replay/roundrep.js'
import '../replay/roundrep.css'

export function ReplayCanvas({ payload, onRound }: { payload: Record<string, unknown>; onRound: (round: number) => void }) {
  const root = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const element = root.current
    if (!element) return
    // The renderer returns a complete disposer.
    return replayRenderer({
      data: payload,
      parentElement: element,
      setTriggerValue: (field: string, value: number) => {
        if (field === 'rnd') onRound(Number(value))
      },
    })
  }, [payload, onRound])
  return <div ref={root} className="replay-canvas-root" />
}
