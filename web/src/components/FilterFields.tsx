import { Input, Select } from './Controls'
import { selectedValues, useFilterParams } from '../lib/params'
import { useTranslations } from '../lib/i18n'

/** A multiple select bound to a repeated URL parameter. */
export function MultiSelect({
  label,
  name,
  size,
  options,
}: {
  label: string
  name: string
  size: number
  options: { value: string; label: string }[]
}) {
  const { params, setMany } = useFilterParams()
  return (
    <label>
      {label}
      <Select multiple size={size} value={params.getAll(name)} onChange={(event) => setMany(name, selectedValues(event.target))}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </Select>
    </label>
  )
}

/** The min / max distance pair bound to distance_min / distance_max. */
export function DistanceRange({ withPlaceholders = false }: { withPlaceholders?: boolean }) {
  const { params, set } = useFilterParams()
  const { t } = useTranslations()
  const field = (key: 'distance_min' | 'distance_max', label: string, placeholder: string) => (
    <label>
      {label}
      <Input
        type="number"
        min="0"
        step="50"
        placeholder={withPlaceholders ? placeholder : undefined}
        value={params.get(key) ?? ''}
        onChange={(event) => set(key, event.target.value)}
      />
    </label>
  )
  return (
    <div className="filter-distance">
      {field('distance_min', t('flt_min_distance', 'Min distance'), t('min', 'Min'))}
      {field('distance_max', t('flt_max_distance', 'Max distance'), t('max', 'Max'))}
    </div>
  )
}
