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
