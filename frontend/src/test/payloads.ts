import type { LoadDay } from '../api/stats'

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
