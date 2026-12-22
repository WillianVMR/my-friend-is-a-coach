import type { LoadDay } from '../api/stats'
import type { CalendarWeek } from '../api/types'
import { calendarExample } from './examples'

/** `count` made-up days in a row, oldest first, the last of them `lastDay`. */
export function loadDays(count: number, lastDay = '2026-11-30'): LoadDay[] {
  const last = Date.parse(`${lastDay}T00:00:00Z`)
  return Array.from({ length: count }, (_, index) => {
    const day = new Date(last - (count - 1 - index) * 86_400_000)
    // Numbers that only have to differ from day to day.
    return {
      day: day.toISOString().slice(0, 10),
      load: index % 3 === 0 ? 0 : 40 + (index % 7) * 10,
      fitness: 30 + index * 0.05,
      fatigue: 35 + (index % 14),
      form: -5 - (index % 14) + index * 0.05,
      ramp: 0.5 + (index % 5) * 0.25,
    }
  })
}

/**
 * The week that starts on `monday` (YYYY-MM-DD), with nothing in it, its days
 * against the today of the Calendar's example, as the server says them.
 */
export function emptyWeek(monday: string): CalendarWeek {
  const start = Date.parse(`${monday}T00:00:00Z`)
  const days = Array.from({ length: 7 }, (_, index) =>
    new Date(start + index * 86_400_000).toISOString().slice(0, 10),
  )
  return {
    first_day: days[0]!,
    last_day: days[6]!,
    summary: {
      activities: 0,
      seconds: 0,
      load: 0,
      load_sources: { ours: 0, total: 0 },
      fitness: null,
      fatigue: null,
      form: null,
      as_of: null,
    },
    planned: null,
    days: days.map((day) => ({
      day,
      when:
        day === calendarExample.today
          ? 'today'
          : day < calendarExample.today!
            ? 'past'
            : 'to_come',
      events: [],
      planned: [],
      activities: [],
    })),
  }
}
