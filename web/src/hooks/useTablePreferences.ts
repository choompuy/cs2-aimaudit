import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ColumnPreferences, TableColumn } from '../lib/tableTypes'
import { normalizeColumnPreferences } from '../lib/tablePreferences'

const PREFERENCES_PREFIX = 'cs2-aimaudit:table:'
const subscribers = new Map<string, Set<(value: ColumnPreferences) => void>>()

function readPreferences(key: string, columns: TableColumn[], defaults: string[]): ColumnPreferences {
  if (typeof window === 'undefined') return normalizeColumnPreferences(null, columns, defaults)
  try {
    const raw = window.localStorage.getItem(key)
    return normalizeColumnPreferences(raw ? (JSON.parse(raw) as unknown) : null, columns, defaults)
  } catch {
    return normalizeColumnPreferences(null, columns, defaults)
  }
}

function notifySubscribers(key: string, value: ColumnPreferences) {
  subscribers.get(key)?.forEach((subscriber) => subscriber(value))
}

/** Persist and synchronize column layout between matching tables and browser tabs. */
export function useTablePreferences(settingsKey: string | undefined, columns: TableColumn[], defaultVisibleKeys: string[]) {
  const storageKey = `${PREFERENCES_PREFIX}${settingsKey ?? columns.map(({ k }) => k).join(',')}`
  const [snapshot, setSnapshot] = useState<{ key: string; value: ColumnPreferences }>(() => ({
    key: storageKey,
    value: readPreferences(storageKey, columns, defaultVisibleKeys),
  }))
  const preferences = useMemo(
    () =>
      normalizeColumnPreferences(
        snapshot.key === storageKey ? snapshot.value : readPreferences(storageKey, columns, defaultVisibleKeys),
        columns,
        defaultVisibleKeys,
      ),
    [snapshot, storageKey, columns, defaultVisibleKeys],
  )

  useEffect(() => {
    if (snapshot.key !== storageKey) {
      setSnapshot({ key: storageKey, value: readPreferences(storageKey, columns, defaultVisibleKeys) })
    }
  }, [storageKey, columns, defaultVisibleKeys, snapshot.key])

  useEffect(() => {
    const sync = (value: ColumnPreferences) => {
      const next = normalizeColumnPreferences(value, columns, defaultVisibleKeys)
      setSnapshot((current) => {
        const unchanged =
          current.key === storageKey &&
          current.value.visible.join('\0') === next.visible.join('\0') &&
          current.value.order.join('\0') === next.order.join('\0')
        return unchanged ? current : { key: storageKey, value: next }
      })
    }
    const onStorage = (event: StorageEvent) => {
      if (event.key !== storageKey) return
      let value: unknown = null
      try {
        value = event.newValue ? (JSON.parse(event.newValue) as unknown) : null
      } catch {
        // Invalid or stale browser data falls back to the current schema defaults.
      }
      sync(normalizeColumnPreferences(value, columns, defaultVisibleKeys))
    }

    const listeners = subscribers.get(storageKey) ?? new Set<(value: ColumnPreferences) => void>()
    listeners.add(sync)
    subscribers.set(storageKey, listeners)
    window.addEventListener('storage', onStorage)

    return () => {
      listeners.delete(sync)
      if (!listeners.size) subscribers.delete(storageKey)
      window.removeEventListener('storage', onStorage)
    }
  }, [storageKey, columns, defaultVisibleKeys])

  const updatePreferences = useCallback(
    (update: (current: ColumnPreferences) => ColumnPreferences) => {
      const next = normalizeColumnPreferences(update(preferences), columns, defaultVisibleKeys)
      setSnapshot({ key: storageKey, value: next })
      try {
        window.localStorage.setItem(storageKey, JSON.stringify(next))
      } catch {
        // Storage may be disabled; the current page remains fully usable.
      }
      notifySubscribers(storageKey, next)
    },
    [storageKey, columns, defaultVisibleKeys, preferences],
  )

  return { preferences, updatePreferences }
}
