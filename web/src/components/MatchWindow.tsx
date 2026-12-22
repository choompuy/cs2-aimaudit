import { Button } from './Controls'
interface Props {
  period: string
  lastN: number
  onSelect: (value: number | 'all') => void
  matchLabel: string
  allLabel: string
  ariaLabel: string
}

const PERIODS = [10, 20, 30] as const

export function MatchWindow({ period, lastN, onSelect, matchLabel, allLabel, ariaLabel }: Props) {
  return (
    <div className="period-switch" aria-label={ariaLabel}>
      {PERIODS.map((n) => {
        const selected = period === 'last_n' && lastN === n
        return (
          <Button variant="unstyled" key={n} aria-pressed={selected} className={selected ? 'selected' : ''} onClick={() => onSelect(n)}>
            {n} {matchLabel}
          </Button>
        )
      })}
      <Button variant="unstyled" aria-pressed={period === 'all'} className={period === 'all' ? 'selected' : ''} onClick={() => onSelect('all')}>
        {allLabel}
      </Button>
    </div>
  )
}
