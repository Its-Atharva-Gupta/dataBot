import { describe, expect, it } from 'vitest'
import { fmt, human, pct, short, tone } from './format'

describe('fmt matches the back end', () => {
  it.each([
    [1234567, null, '1,234,567'],
    [1234567.89, null, '1,234,568'],
    [45.6, null, '45.6'],
    [45, null, '45'],
    [3.256, null, '3.26'],
    [-12, null, '−12'],
    [1200, '$', '$1,200'],
    [43.94, '%', '43.9%'],
    [null, null, 'n/a'],
    [0.004, null, '0'],
  ])('fmt(%s, %s) = %s', (x, unit, out) => {
    expect(fmt(x as number | null, unit as string | null)).toBe(out)
  })
})

describe('short axis labels', () => {
  it.each([
    [980, '980'],
    [1500, '1.5k'],
    [45200, '45k'],
    [1_234_567, '1.2M'],
    [23_000_000, '23M'],
    [-2500, '−2.5k'],
  ])('short(%s) = %s', (x, out) => {
    expect(short(x)).toBe(out)
  })
})

describe('pct and human', () => {
  it('signs percentages', () => {
    expect(pct(-10.66)).toBe('−10.7%')
    expect(pct(12.34, true)).toBe('+12.3%')
    expect(pct(0, true)).toBe('0.0%')
  })
  it('humanises column names', () => {
    expect(human('resolution_hours')).toBe('resolution hours')
    expect(human('Sales')).toBe('Sales')
  })
})

describe('tone follows meaning', () => {
  it('colours by good or bad news', () => {
    expect(tone('up')).toBe('up')
    expect(tone('down')).toBe('down')
    expect(tone('down', 'down')).toBe('up')   // resolution time fell: good
    expect(tone('up', 'down')).toBe('down')   // costs rose: bad
    expect(tone('flat')).toBe('')
  })
})
