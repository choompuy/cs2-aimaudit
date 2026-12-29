import { Button } from './Controls'
interface Props {
  period: string
  lastN: number
  onSelect: (value: number) => void
  matchLabel: string
  ariaLabel: string
}

const PERIODS = [30, 60, 90] as const

export function MatchWindow({ period, lastN, onSelect, matchLabel, ariaLabel }: Props) {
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
    </div>
  )
}
