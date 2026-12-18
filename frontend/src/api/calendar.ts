import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { getJson } from './http'
import type { Calendar } from './types'
import { whenAwake } from './wake'

/**
 * What the Calendar reads (spec 4.1 and 16).
 *
 * A period is answered in whole weeks, each with what was planned and what was
 * done, and what it adds up to on either side. Every number, share and verdict
 * comes from the backend; nothing is added up here (decisions D1 and D2).
 */

export type {
  Calendar,
  CalendarActivity,
  CalendarDay,
  CalendarEvent,
  CalendarWeek,
  NoTarget,
  PlannedIntensity,
  PlannedZone,
  WeekPlanned,
  WeekSummary,
} from './types'

/** An answer, with the period it was asked for. */
export interface Asked {
  from: string
  to: string
  calendar: Calendar
}

/**
 * The weeks that share a day with the period from `from` to `to` (YYYY-MM-DD).
 *
 * While another period is on its way, the one on screen stays. So an answer
 * carries its own period: what is on screen names itself, whatever was asked
 * for since.
 */
export function useCalendar(from: string, to: string) {
  return useQuery({
    queryKey: ['calendar', from, to],
    queryFn: ({ signal }): Promise<Asked> =>
      whenAwake(
        async () => ({
          from,
          to,
          calendar: await getJson<Calendar>(
            `/api/v1/calendar?from=${from}&to=${to}`,
          ),
        }),
        signal,
      ),
    placeholderData: keepPreviousData,
  })
}
