import type { AvailabilityWindow, WindowSport } from '../../api/types'

/**
 * The windows of a day: how they read, and how they stand in a form. They
 * belong to no day in particular, so a day of the weekly template and a
 * single day of the calendar use them alike.
 */

/** The sports a window can be for, in the order the server answers them and the form shows them. */
export const WINDOW_SPORTS: readonly WindowSport[] = ['bike', 'run', 'swim']

/** "any sport", "swim only", "bike and run", "bike, run and swim". */
export function sportsInWords(sports: WindowSport[] | null): string {
  if (sports === null) return 'any sport'
  if (sports.length === 1) return `${sports[0]} only`
  const last = sports[sports.length - 1]
  return `${sports.slice(0, -1).join(', ')} and ${last}`
}

/** "06:00 to 07:15, any sport": the times as the server writes them. */
export function windowInWords(window: AvailabilityWindow): string {
  return `${window.start} to ${window.end}, ${sportsInWords(window.sports)}`
}

/** A window as it stands in a form: the times as typed, the sports as ticked. */
export interface WindowDraft {
  /** Tells the rows apart while they are added and removed; never sent. */
  key: number
  /** "HH:MM", or empty while the browser holds no whole time. */
  start: string
  end: string
  /** What is ticked. None ticked: any sport. */
  sports: WindowSport[]
  /** Added in this form, so its first field takes the focus. */
  added: boolean
}

let made = 0

function nextKey(): number {
  made += 1
  return made
}

/** The windows as stored, to change them. */
export function storedWindows(windows: AvailabilityWindow[]): WindowDraft[] {
  return windows.map((one) => ({
    key: nextKey(),
    start: one.start,
    end: one.end,
    sports: one.sports === null ? [] : [...one.sports],
    added: false,
  }))
}

/** A new row, with empty times and any sport. */
export function newWindow(): WindowDraft {
  return { key: nextKey(), start: '', end: '', sports: [], added: true }
}

/**
 * What the rows send: the times as typed, in the order on the screen, which
 * the server puts in order itself; the sports ticked, in the order of the
 * boxes, or null when none is.
 */
export function sentWindows(windows: WindowDraft[]): AvailabilityWindow[] {
  return windows.map((one) => ({
    start: one.start,
    end: one.end,
    sports:
      one.sports.length === 0
        ? null
        : WINDOW_SPORTS.filter((sport) => one.sports.includes(sport)),
  }))
}

/** Whether a row has a time the browser holds nothing for, which cannot be sent at all. */
export function hasEmptyTime(windows: WindowDraft[]): boolean {
  return windows.some((one) => one.start === '' || one.end === '')
}
