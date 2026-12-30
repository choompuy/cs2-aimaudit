import { useCallback, useEffect, useState } from 'react'

const PREFIX = 'cs2-aimaudit:state:'

function read<T>(key: string, initial: T): T {
  try {
    const raw = window.localStorage.getItem(PREFIX + key)
    return raw == null ? initial : (JSON.parse(raw) as T)
  } catch {
    return initial
  }
}

/** useState that survives restarts: the value is mirrored into localStorage.
    When `key` changes the state is re-read, so per-entity keys stay independent. */
export function usePersistentState<T>(key: string, initial: T) {
  const [snapshot, setSnapshot] = useState(() => ({ key, value: read(key, initial) }))
  useEffect(() => {
    if (snapshot.key !== key) setSnapshot({ key, value: read(key, initial) })
  }, [key, initial, snapshot.key])
  const value = snapshot.key === key ? snapshot.value : read(key, initial)
  const set = useCallback(
    (next: T | ((current: T) => T)) => {
      setSnapshot((current) => {
        const base = current.key === key ? current.value : read(key, initial)
        const resolved = typeof next === 'function' ? (next as (current: T) => T)(base) : next
        try {
          window.localStorage.setItem(PREFIX + key, JSON.stringify(resolved))
        } catch {
          // Storage may be disabled; the current page remains fully usable.
        }
        return { key, value: resolved }
      })
    },
    [key, initial],
  )
  return [value, set] as const
}
