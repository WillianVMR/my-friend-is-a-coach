/**
 * How numbers and days are written on screen.
 *
 * Formatting only: the numbers themselves come from the backend, and nothing
 * here or anywhere else in the frontend computes one (decisions D1 and D2).
 */

const dayFormat = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
})

const oneDecimal = new Intl.NumberFormat('en-GB', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  // No sign on a value that rounds to zero.
  signDisplay: 'negative',
})

const signedOneDecimal = new Intl.NumberFormat('en-GB', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  signDisplay: 'exceptZero',
})

/** A real minus sign instead of the hyphen the formatter writes. */
const withMinus = (text: string) => text.replace('-', '\u2212')

/** The moment a calendar day (YYYY-MM-DD) starts, in UTC, so it never shifts with the viewer's time zone. */
export function dayToDate(day: string): Date {
  return new Date(`${day}T00:00:00Z`)
}

/** "2026-11-30" as "30 Nov 2026". */
export function formatDay(day: string): string {
  return dayFormat.format(dayToDate(day))
}

/** A training number with one decimal: 43.2, \u22127.8. */
export function formatNumber(value: number): string {
  return withMinus(oneDecimal.format(value))
}

/** A change, with its direction: +2.1, \u22120.4, 0.0. */
export function formatChange(value: number): string {
  return withMinus(signedOneDecimal.format(value))
}

const whole = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 0 })

/** Power in whole watts: 262 W. */
export function formatWatts(watts: number): string {
  return `${whole.format(watts)} W`
}

/** A length of time the way it is said: 45 s, 1 min 15 s, 20 min, 1 h 15 min, 3 h. */
export function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds} s`
  if (seconds < 3600) {
    const rest = seconds % 60
    const minutes = `${Math.floor(seconds / 60)} min`
    return rest === 0 ? minutes : `${minutes} ${rest} s`
  }
  const rest = Math.floor((seconds % 3600) / 60)
  const hours = `${Math.floor(seconds / 3600)} h`
  return rest === 0 ? hours : `${hours} ${rest} min`
}

const signedWhole = new Intl.NumberFormat('en-GB', {
  maximumFractionDigits: 0,
  signDisplay: 'exceptZero',
})

/** A difference in whole watts, with its direction: +3 W, \u22122 W, 0 W. */
export function formatWattsChange(watts: number): string {
  return `${withMinus(signedWhole.format(watts))} W`
}

const percent = new Intl.NumberFormat('en-GB', {
  style: 'percent',
  maximumFractionDigits: 1,
})

/** A share as a percentage: 0.95 as 95%. */
export function formatShare(share: number): string {
  return percent.format(share)
}

const dateTimeFormat = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

/** An instant, in the viewer's own time zone: 30 Nov 2026, 19:55. */
export function formatDateTime(instant: string): string {
  return dateTimeFormat.format(new Date(instant))
}

/** A number of things, with the word in its right form: 1 day, 2 days. */
export function countOf(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`
}
