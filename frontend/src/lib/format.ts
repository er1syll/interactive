/** Locale-aware formatting of dates, relative times and numbers. */

const MINUTE = 60_000
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR

export function formatDateTime(iso: string, lng: string): string {
  return new Intl.DateTimeFormat(lng, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(iso),
  )
}

/** "in 30 days" / "через 30 дней", "3 hours ago" / "3 часа назад". */
export function formatRelative(iso: string, lng: string, now: number = Date.now()): string {
  const diff = new Date(iso).getTime() - now
  const rtf = new Intl.RelativeTimeFormat(lng, { numeric: 'auto' })
  const abs = Math.abs(diff)
  if (abs >= DAY) return rtf.format(Math.round(diff / DAY), 'day')
  if (abs >= HOUR) return rtf.format(Math.round(diff / HOUR), 'hour')
  return rtf.format(Math.round(diff / MINUTE), 'minute')
}

export function formatNumber(value: number, lng: string, maxFractionDigits = 3): string {
  return new Intl.NumberFormat(lng, { maximumFractionDigits: maxFractionDigits }).format(value)
}
