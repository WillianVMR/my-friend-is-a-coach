import type { Weekday } from '../../api/types'

/** The days of the week, Monday first: the order every list of them stands in. */
export const WEEKDAYS: readonly Weekday[] = [
  'mon',
  'tue',
  'wed',
  'thu',
  'fri',
  'sat',
  'sun',
]

/**
 * The days of the week in English, whatever language is spoken: the coach's
 * cards read them. A page in words reads `weekdayNow` (`planning/words.ts`).
 */
export const WEEKDAY_NAMES: Record<Weekday, string> = {
  mon: 'Monday',
  tue: 'Tuesday',
  wed: 'Wednesday',
  thu: 'Thursday',
  fri: 'Friday',
  sat: 'Saturday',
  sun: 'Sunday',
}
