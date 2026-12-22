import { Button, Input } from './Controls'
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
  const movable = preferences.order.filter((key) => !pinned.has(key))
  const updateVisibility = (key: string, checked: boolean) => onChange((current) => withVisibility(current, key, checked))
  const move = (key: string, direction: -1 | 1) => onChange((current) => withMovedColumn(current, key, direction, pinned))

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
          <div className="table-column-list">
            {preferences.order.map((key) => {
              const column = columnByKey.get(key)
              if (!column) return null
              return (
                <ColumnItem
                  key={key}
                  column={column}
                  checked={visible.has(key)}
                  onlyOne={visible.has(key) && visible.size === 1}
                  pinned={pinned.has(key)}
                  index={movable.indexOf(key)}
                  movableCount={movable.length}
                  onVisibility={updateVisibility}
                  onMove={move}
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

/** The preferences with one column moved a step; pinned columns stay first and never move. */
export function withMovedColumn(current: ColumnPreferences, key: string, direction: -1 | 1, pinned: Set<string>): ColumnPreferences {
  const order = current.order.filter((item) => !pinned.has(item))
  const index = order.indexOf(key)
  const target = index + direction
  if (index < 0 || target < 0 || target >= order.length) return current
  ;[order[index], order[target]] = [order[target], order[index]]
  return { ...current, order: [...current.order.filter((item) => pinned.has(item)), ...order] }
}

function ColumnItem({
  column,
  checked,
  onlyOne,
  pinned,
  index,
  movableCount,
  onVisibility,
  onMove,
  t,
}: {
  column: TableColumn
  checked: boolean
  onlyOne: boolean
  pinned: boolean
  index: number
  movableCount: number
  onVisibility: (key: string, checked: boolean) => void
  onMove: (key: string, direction: -1 | 1) => void
  t: Translate
}) {
  const key = column.k
  return (
    <div className="table-column-item">
      <label title={column.h || column.l}>
        <Input type="checkbox" checked={checked} disabled={onlyOne} onChange={(event) => onVisibility(key, event.currentTarget.checked)} />
        <span>{column.l}</span>
        {pinned && <small>{t('pinned_column', 'Pinned')}</small>}
      </label>
      <div className="table-column-order">
        <Button
          scale="sm"
          type="button"
          aria-label={`${t('move_up', 'Move up')}: ${column.l}`}
          title={t('move_up', 'Move up')}
          disabled={pinned || index <= 0}
          onClick={() => onMove(key, -1)}
        >
          ↑
        </Button>
        <Button
          scale="sm"
          type="button"
          aria-label={`${t('move_down', 'Move down')}: ${column.l}`}
          title={t('move_down', 'Move down')}
          disabled={pinned || index < 0 || index >= movableCount - 1}
          onClick={() => onMove(key, 1)}
        >
          ↓
        </Button>
      </div>
    </div>
  )
}
