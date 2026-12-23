import { dayToDate } from '../format'

/**
 * "On" before the weekday of "2026-11-23" in Portuguese: "na segunda-feira",
 * but "no sábado" and "no domingo", the only two that are masculine.
 */
export function onItsWeekday(day: string): 'na' | 'no' {
  const weekday = dayToDate(day).getUTCDay()
  return weekday === 0 || weekday === 6 ? 'no' : 'na'
}
