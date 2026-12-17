import type { ColumnPreferences, TableColumn } from './tableTypes'

export function normalizeColumnPreferences(value: unknown, columns: TableColumn[], defaults: string[]): ColumnPreferences {
  const keys = columns.map(({ k }) => k)
  const allowed = new Set(keys)
  const candidate = value && typeof value === 'object' ? (value as Partial<ColumnPreferences>) : {}
  const savedOrder = Array.isArray(candidate.order) ? candidate.order.filter((key): key is string => typeof key === 'string' && allowed.has(key)) : []
  const uniqueOrder = [...new Set([...savedOrder, ...keys])]
  const pinned = columns.filter(({ s }) => s).map(({ k }) => k)
  const order = [...pinned, ...uniqueOrder.filter((key) => !pinned.includes(key))]
  const savedVisible = Array.isArray(candidate.visible)
    ? candidate.visible.filter((key): key is string => typeof key === 'string' && allowed.has(key))
    : defaults
  const visible = [...new Set(savedVisible)]

  return {
    visible: visible.length ? visible : defaults.length ? defaults : keys.slice(0, 1),
    order,
  }
}
