import { describe, expect, it } from 'vitest'

import { formatNumber, formatRelative } from './format.ts'

const NOW = Date.parse('2026-10-03T12:00:00Z')
const at = (ms: number) => new Date(NOW + ms).toISOString()
const DAY = 86_400_000

describe('formatRelative', () => {
  it('speaks the user language', () => {
    expect(formatRelative(at(30 * DAY), 'en', NOW)).toBe('in 30 days')
    expect(formatRelative(at(30 * DAY), 'ru', NOW)).toBe('через 30 дней')
    expect(formatRelative(at(-3 * 3_600_000), 'en', NOW)).toBe('3 hours ago')
    expect(formatRelative(at(-3 * 3_600_000), 'ru', NOW)).toBe('3 часа назад')
  })

  it('uses words for tomorrow and now', () => {
    expect(formatRelative(at(DAY), 'en', NOW)).toBe('tomorrow')
    expect(formatRelative(at(10_000), 'ru', NOW)).toBe('в эту минуту')
  })
})

describe('formatNumber', () => {
  it('uses the decimal separator of the language', () => {
    expect(formatNumber(1.1, 'ru')).toBe('1,1')
    expect(formatNumber(1.1, 'en')).toBe('1.1')
    expect(formatNumber(2.10799, 'en')).toBe('2.108')
  })
})
