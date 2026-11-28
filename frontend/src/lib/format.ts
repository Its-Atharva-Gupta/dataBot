// Number formatting, matching backend/app/analysis/format.py so a figure reads the same everywhere.

const CURRENCY = '$€£₹¥'

export function fmt(x: number | null | undefined, unit?: string | null): string {
  if (x === null || x === undefined || Number.isNaN(x)) return 'n/a'
  const a = Math.abs(x)
  let body: string
  if (a >= 1000 || Number.isInteger(x)) body = Math.round(a).toLocaleString('en-US')
  else if (a >= 10) body = trim(a.toFixed(1))
  else body = trim(a.toFixed(2))
  const sign = x < 0 && /[1-9]/.test(body) ? '−' : ''
  if (unit === '%') return `${sign}${body}%`
  if (unit && CURRENCY.includes(unit)) return `${sign}${unit}${body}`
  return `${sign}${body}`
}

/** Compact axis labels: 1.2M, 45k, 980. */
export function short(x: number | null | undefined, unit?: string | null): string {
  if (x === null || x === undefined || Number.isNaN(x)) return ''
  const a = Math.abs(x)
  const sign = x < 0 ? '−' : ''
  let body: string
  if (a >= 1e9) body = trim((a / 1e9).toFixed(a >= 1e10 ? 0 : 1)) + 'B'
  else if (a >= 1e6) body = trim((a / 1e6).toFixed(a >= 1e7 ? 0 : 1)) + 'M'
  else if (a >= 1e4) body = Math.round(a / 1e3) + 'k'
  else if (a >= 1000) body = trim((a / 1e3).toFixed(1)) + 'k'
  else body = fmt(a)
  if (unit === '%') return `${sign}${body}%`
  if (unit && CURRENCY.includes(unit)) return `${sign}${unit}${body}`
  return sign + body
}

export function pct(x: number | null | undefined, signed = false): string {
  if (x === null || x === undefined || Number.isNaN(x)) return 'n/a'
  const body = `${Math.abs(x).toFixed(1)}%`
  if (!signed) return (x < 0 ? '−' : '') + body
  return (x > 0 ? '+' : x < 0 ? '−' : '') + body
}

function trim(s: string): string {
  return s.includes('.') ? s.replace(/0+$/, '').replace(/\.$/, '') : s
}

/** "resolution_hours" -> "resolution hours" */
export function human(name: string | null | undefined): string {
  return String(name ?? '').replace(/_+/g, ' ').trim()
}

/** Colour a change by what it means, not its sign: down is good news for hours, costs, bounce rate. */
export function tone(direction: 'up' | 'down' | 'flat' | null | undefined, better: 'up' | 'down' = 'up'): 'up' | 'down' | '' {
  if (!direction || direction === 'flat') return ''
  return direction === better ? 'up' : 'down'
}
