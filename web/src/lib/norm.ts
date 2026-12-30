import { type Translate } from './i18n'
import { type Benchmark } from './stats'

/** The benchmark of a metric in words: where "good" and "excellent" start. */
export function normText({ best, bands: [great, ok] }: Benchmark, unit: string, t: Translate): string {
  const text =
    best === 'low' ? t('norm_low', 'Good: up to {ok}. Excellent: up to {great}.') : t('norm_high', 'Good: from {ok}. Excellent: from {great}.')
  return text.replace('{ok}', `${ok}${unit}`).replace('{great}', `${great}${unit}`)
}
