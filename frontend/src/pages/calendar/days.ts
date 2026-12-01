/**
 * Days as the Calendar's address and its requests name them: YYYY-MM-DD.
 *
 * Calendar arithmetic only: which day is a month's last, which month comes
 * next. Nothing here is a training number. Where a week starts is not decided
 * here either: the backend answers in whole weeks (spec 4.1).
 */

const WRITTEN = /^\d{4}-\d{2}-\d{2}$/
const DAY_MS = 86_400_000

const written = (date: Date) => date.toISOString().slice(0, 10)
const startOf = (day: string) => new Date(`${day}T00:00:00Z`)

/** The year and the month of a day, as numbers; January is 1. */
function parts(day: string): [number, number] {
  return [Number(day.slice(0, 4)), Number(day.slice(5, 7))]
}

/** What an address gave as a day, if it is one. */
export function readDay(text: string | null): string | null {
  if (text === null || !WRITTEN.test(text)) return null
  const date = startOf(text)
  if (Number.isNaN(date.getTime())) return null
  // 30 February is read as 2 March. That is not what was written.
  return written(date) === text ? text : null
}

/** Today where the screen is. Which day it is for the athlete, the backend says. */
export function today(): string {
  const now = new Date()
  const two = (value: number) => String(value).padStart(2, '0')
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`
}

/** The first and the last day of the month a day is in. */
export function monthOf(day: string): { first: string; last: string } {
  const [year, month] = parts(day)
  return {
    first: `${day.slice(0, 7)}-01`,
    // Day 0 of the next month is the last of this one.
    last: written(new Date(Date.UTC(year, month, 0))),
  }
}

/** The first day of the month `by` months after the one a day is in. */
export function shiftMonths(day: string, by: number): string {
  const [year, month] = parts(day)
  return written(new Date(Date.UTC(year, month - 1 + by, 1)))
}

/** The day `by` days after a day. */
export function shiftDays(day: string, by: number): string {
  return written(new Date(startOf(day).getTime() + by * DAY_MS))
}
