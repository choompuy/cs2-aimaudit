import { Button } from './Controls'
import { useTranslations } from '../lib/i18n'

const SIDES: Array<[string, string, string]> = [
  ['All', 'flt_side_both', 'Both sides'],
  ['CT', 'side_ct', 'CT'],
  ['T', 'side_t', 'T'],
]

/** Side as a three-way segmented switch (All / CT / T). */
export function SideFilter({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const { t } = useTranslations()
  return (
    <div className="period-switch side-filter" aria-label={t('flt_side', 'Side')}>
      {SIDES.map(([id, key, fallback]) => (
        <Button variant="unstyled" key={id} aria-pressed={value === id} className={value === id ? 'selected' : ''} onClick={() => onChange(id)}>
          {t(key, fallback)}
        </Button>
      ))}
    </div>
  )
}
