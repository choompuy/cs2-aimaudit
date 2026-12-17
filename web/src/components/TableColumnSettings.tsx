import { useTranslations } from '../lib/i18n'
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
  const updateVisibility = (key: string, checked: boolean) =>
    onChange((current) => ({
      ...current,
      visible: checked ? [...current.visible, key] : current.visible.filter((item) => item !== key),
    }))
  const move = (key: string, direction: -1 | 1) =>
    onChange((current) => {
      const order = current.order.filter((item) => !pinned.has(item))
      const index = order.indexOf(key)
      const target = index + direction
      if (index < 0 || target < 0 || target >= order.length) return current
      ;[order[index], order[target]] = [order[target], order[index]]
      return { ...current, order: [...current.order.filter((item) => pinned.has(item)), ...order] }
    })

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
              <button type="button" onClick={() => onChange((current) => ({ ...current, visible: columns.map(({ k }) => k) }))}>
                {t('all_columns', 'All columns')}
              </button>
              <button type="button" onClick={() => onChange((current) => ({ ...current, visible: defaults }))}>
                {t('basic_columns', 'Basic only')}
              </button>
            </div>
          </div>
          <div className="table-column-list">
            {preferences.order.map((key) => {
              const column = columnByKey.get(key)
              if (!column) return null
              const pinnedColumn = pinned.has(key)
              const index = movable.indexOf(key)
              return (
                <div className="table-column-item" key={key}>
                  <label title={column.h || column.l}>
                    <input
                      type="checkbox"
                      checked={visible.has(key)}
                      disabled={visible.has(key) && visible.size === 1}
                      onChange={(event) => updateVisibility(key, event.currentTarget.checked)}
                    />
                    <span>{column.l}</span>
                    {pinnedColumn && <small>{t('pinned_column', 'Pinned')}</small>}
                  </label>
                  <div className="table-column-order">
                    <button
                      type="button"
                      aria-label={`${t('move_up', 'Move up')}: ${column.l}`}
                      title={t('move_up', 'Move up')}
                      disabled={pinnedColumn || index <= 0}
                      onClick={() => move(key, -1)}
                    >
                      ↑
                    </button>
                    <button
                      type="button"
                      aria-label={`${t('move_down', 'Move down')}: ${column.l}`}
                      title={t('move_down', 'Move down')}
                      disabled={pinnedColumn || index < 0 || index >= movable.length - 1}
                      onClick={() => move(key, 1)}
                    >
                      ↓
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
          <div className="table-settings-footer">
            <span>{t('table_settings_hint', 'Your choices are saved in this browser.')}</span>
            <button type="button" onClick={() => onChange(() => ({ visible: defaults, order: columns.map(({ k }) => k) }))}>
              {t('reset_defaults', 'Reset to defaults')}
            </button>
          </div>
        </div>
      </details>
    </div>
  )
}
