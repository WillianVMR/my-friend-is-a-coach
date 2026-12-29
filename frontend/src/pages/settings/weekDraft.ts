import type {
  Availability,
  AvailabilitySent,
  Weekday,
} from '../../api/availability'
import { asSent, asTyped } from '../../words/typed'
import {
  hasEmptyTime,
  sentWindows,
  storedWindows,
  type WindowDraft,
} from './windows'

/** What stands in the form of the week: each day's rows and the limits as typed, nothing read into them. */
export interface WeekDraft {
  /** The seven days, in the order the server gave them: Monday first. */
  days: { day: Weekday; windows: WindowDraft[] }[]
  sessions: 1 | 2
  /** As typed. Empty: the windows are the limit. */
  weeklyHours: string
  /** Counts the times the form was opened, so that each opening is a new form. */
  opened: number
}

/** The form for the week as stored, to change it. */
export function storedWeek(stored: Availability, opened: number): WeekDraft {
  return {
    days: stored.week.map(({ day, windows }) => ({
      day,
      windows: storedWindows(windows),
    })),
    sessions: stored.max_sessions_per_day,
    weeklyHours:
      stored.weekly_hours_max === null
        ? ''
        : asTyped(String(stored.weekly_hours_max)),
    opened,
  }
}

/**
 * What the form sends: the whole week, every day once, for the server to
 * check and to put in order.
 *
 * Empty weekly hours are null. Hours that cannot be read as a number are sent
 * as 0, which the server refuses in its sentence about the weekly hours,
 * rather than dropped as if nothing were typed. Their decimal mark is the
 * language's (`words/typed.ts`). Nothing is added up, sorted or rounded here.
 */
export function sentWeek(draft: WeekDraft): AvailabilitySent {
  const hours = draft.weeklyHours.trim()
  const read = Number(asSent(hours))
  return {
    week: draft.days.map(({ day, windows }) => ({
      day,
      windows: sentWindows(windows),
    })),
    max_sessions_per_day: draft.sessions,
    weekly_hours_max: hours === '' ? null : Number.isFinite(read) ? read : 0,
  }
}

/** Whether some row of the week has a time the browser holds nothing for. */
export function weekHasEmptyTime(draft: WeekDraft): boolean {
  return draft.days.some(({ windows }) => hasEmptyTime(windows))
}
