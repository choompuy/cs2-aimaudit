import { Select } from './Controls'
import { useTranslations } from '../lib/i18n'

export function SideFilter({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const { t } = useTranslations()
  return (
    <label>
      {t('flt_side', 'Side')}
      <Select value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="All">{t('flt_side_both', 'Both sides')}</option>
        <option value="CT">{t('side_ct', 'CT')}</option>
        <option value="T">{t('side_t', 'T')}</option>
      </Select>
    </label>
  )
}
