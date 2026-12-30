/** Number formatting parity with ui/fmt.py. */
const DASH = '—'

function number(value: number | null, digits: number): string {
  if (value === null || !Number.isFinite(value)) return DASH
  return new Intl.NumberFormat('en-US', {
    useGrouping: false,
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    roundingMode: 'halfEven',
  }).format(value)
}

export function fmtRatio(value: number | null, digits = 2): string {
  return number(value, digits)
}
export function fmtPct(value: number | null, digits = 0): string {
  return `${number(value, digits)}%`
}
export function fmtDeg(value: number | null, digits = 1): string {
  return `${number(value, digits)}°`
}
export function fmtSeconds(value: number | null, digits = 2): string {
  return `${number(value, digits)} s`
}
export function fmtMoney(value: number | null): string {
  return `$${value === null || !Number.isFinite(value) ? DASH : new Intl.NumberFormat('en-US', { maximumFractionDigits: 0, roundingMode: 'halfEven', useGrouping: false }).format(value)}`
}

const BYTE_UNITS = ['B', 'KB', 'MB', 'GB', 'TB']

export function fmtBytes(value: number | null | undefined): string {
  if (!value || !Number.isFinite(value)) return '0 B'
  const power = Math.min(Math.floor(Math.log(value) / Math.log(1024)), BYTE_UNITS.length - 1)
  return `${(value / 1024 ** power).toFixed(power ? 1 : 0)} ${BYTE_UNITS[power]}`
}
