import { Button, Input } from './Controls'
import { useState } from 'react'
import { useTranslations, type Translate } from '../lib/i18n'
import type { ColumnPreferences, TableColumn } from '../lib/tableTypes'

interface TableColumnSettingsProps {
  columns: TableColumn[]
  defaults: string[]
  preferences: ColumnPreferences
  onChange: (update: (current: ColumnPreferences) => ColumnPreferences) => void
}

export function TableColumnSettings({ columns, defaults, preferences, onChange }: TableColumnSettingsProps) {
  const { t } = useTranslations()
  const columnByKey = new Map<string, TableColumn>(columns.map((column) => [column.k, column] as const))
  const visible = new Set(preferences.visible)
  const pinned = new Set(columns.filter((column) => column.s).map((column) => column.k))
  const updateVisibility = (key: string, checked: boolean) => onChange((current) => withVisibility(current, key, checked))
  const [dragKey, setDragKey] = useState<string | null>(null)
  // live order while dragging; committed to preferences once, on drop
  const [draft, setDraft] = useState<string[] | null>(null)
  const order = draft ?? preferences.order
  const endDrag = () => {
    setDragKey(null)
    setDraft(null)
  }
  const commitDrag = () => {
    if (draft) onChange((current) => ({ ...current, order: draft }))
    endDrag()
  }
  const dragStart = (key: string) => (event: React.DragEvent<HTMLElement>) => {
    event.dataTransfer.setData('text/plain', key)
    event.dataTransfer.effectAllowed = 'move'
    setDragKey(key)
  }
  const dragOver = (key: string) => (event: React.DragEvent<HTMLElement>) => {
    const dragged = dragKey
    if (!dragged || key === dragged || pinned.has(key) || pinned.has(dragged)) return
    event.preventDefault()
    event.dataTransfer.dropEffect = 'move'
    const rect = event.currentTarget.getBoundingClientRect()
    const edge = event.clientY < rect.top + rect.height / 2 ? 'before' : 'after'
    setDraft((current) => moveColumnKey(current ?? preferences.order, dragged, key, edge, pinned) ?? current)
  }
  const dropOn = (event: React.DragEvent<HTMLElement>) => {
    event.preventDefault()
    event.stopPropagation()
    commitDrag()
  }
  const listDragOver = (event: React.DragEvent<HTMLElement>) => {
    if (dragKey) event.preventDefault()
  }
  const listDrop = (event: React.DragEvent<HTMLElement>) => {
    event.preventDefault()
    commitDrag()
  }

  return (
    <div className="aa-table-toolbar">
      <details className="filter-popover table-settings-popover">
        <summary>
          {t('table_settings', 'Table settings')}{' '}
          <span className="table-settings-count">
            {visible.size}/{columns.length}
          </span>
        </summary>
        <div className="filter-panel table-settings-panel">
          <div className="table-settings-heading">
            <strong>{t('table_columns', 'Displayed columns')}</strong>
            <div className="table-settings-actions">
              <Button scale="sm" type="button" onClick={() => onChange((current) => ({ ...current, visible: columns.map(({ k }) => k) }))}>
                {t('all_columns', 'All columns')}
              </Button>
              <Button scale="sm" type="button" onClick={() => onChange((current) => ({ ...current, visible: defaults }))}>
                {t('basic_columns', 'Basic only')}
              </Button>
            </div>
          </div>
          <div className="table-column-list" onDragOver={listDragOver} onDrop={listDrop}>
            {order.map((key) => {
              const column = columnByKey.get(key)
              if (!column) return null
              return (
                <ColumnItem
                  key={key}
                  column={column}
                  checked={visible.has(key)}
                  onlyOne={visible.has(key) && visible.size === 1}
                  pinned={pinned.has(key)}
                  dragging={dragKey === key}
                  onVisibility={updateVisibility}
                  onDragStart={dragStart(key)}
                  onDragOver={dragOver(key)}
                  onDrop={dropOn}
                  onDragEnd={endDrag}
                  t={t}
                />
              )
            })}
          </div>
          <div className="table-settings-footer">
            <span>{t('table_settings_hint', 'Your choices are saved in this browser.')}</span>
            <Button scale="sm" type="button" onClick={() => onChange(() => ({ visible: defaults, order: columns.map(({ k }) => k) }))}>
              {t('reset_defaults', 'Reset to defaults')}
            </Button>
          </div>
        </div>
      </details>
    </div>
  )
}

/** The preferences with one column shown or hidden. */
export function withVisibility(current: ColumnPreferences, key: string, checked: boolean): ColumnPreferences {
  return { ...current, visible: checked ? [...current.visible, key] : current.visible.filter((item) => item !== key) }
}

/** `order` with `key` moved before/after `target`; pinned keys stay first. Null when nothing would change. */
export function moveColumnKey(order: string[], key: string, target: string, edge: 'before' | 'after', pinned: Set<string>): string[] | null {
  const movable = order.filter((item) => !pinned.has(item))
  if (!movable.includes(key) || !movable.includes(target) || key === target) return null
  const rest = movable.filter((item) => item !== key)
  const at = rest.indexOf(target)
  rest.splice(edge === 'before' ? at : at + 1, 0, key)
  const next = [...order.filter((item) => pinned.has(item)), ...rest]
  return next.length === order.length && next.every((item, i) => item === order[i]) ? null : next
}

function ColumnItem({
  column,
  checked,
  onlyOne,
  pinned,
  dragging,
  onVisibility,
  onDragStart,
  onDragOver,
  onDrop,
  onDragEnd,
  t,
}: {
  column: TableColumn
  checked: boolean
  onlyOne: boolean
  pinned: boolean
  dragging: boolean
  onVisibility: (key: string, checked: boolean) => void
  onDragStart: (event: React.DragEvent<HTMLElement>) => void
  onDragOver: (event: React.DragEvent<HTMLElement>) => void
  onDrop: (event: React.DragEvent<HTMLElement>) => void
  onDragEnd: () => void
  t: Translate
}) {
  const key = column.k
  return (
    <div
      className={`table-column-item${checked ? '' : ' off'}${dragging ? ' dragging' : ''}`}
      draggable={!pinned}
      onDragStart={onDragStart}
      onDragOver={onDragOver}
      onDrop={onDrop}
      onDragEnd={onDragEnd}
    >
      <label title={column.h || column.l}>
        <Input type="checkbox" checked={checked} disabled={onlyOne} onChange={(event) => onVisibility(key, event.currentTarget.checked)} />
        <span>{column.l}</span>
        {pinned && <small>{t('pinned_column', 'Pinned')}</small>}
      </label>
    </div>
  )
}
