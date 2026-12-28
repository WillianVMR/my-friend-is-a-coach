import type { AvailabilityWindow, WindowSport } from '../../api/types'
import { catalog, wordsNow } from '../../words/catalog'
import { listOf } from '../../words/intl'
import { planSportInLineWords } from '../planning/planWords'

/**
 * The windows of a day: how they read, and how they stand in a form. They
 * belong to no day in particular, so a day of the weekly template and a
 * single day of the calendar use them alike.
 */

/** The sports a window can be for, in the order the server answers them and the form shows them. */
export const WINDOW_SPORTS: readonly WindowSport[] = ['bike', 'run', 'swim']

/** A window of a day and the sports it is for. Settings and Planning's editor say it alike. */
export const windowWords = catalog({
  en: {
    /** Its times as the server writes them, and the sports it is for. */
    window: (start: string, end: string, sports: string) =>
      `${start} to ${end}, ${sports}`,
    anySport: 'any sport',
    /** It takes the sport inside a line. Several are joined by `listOf`. */
    onlySport: (sport: string) => `${sport} only`,
  },
  pt: {
    window: (start, end, sports) => `${start} a ${end}, ${sports}`,
    anySport: 'qualquer esporte',
    onlySport: (sport) => `só ${sport}`,
  },
  es: {
    window: (start, end, sports) => `${start} a ${end}, ${sports}`,
    anySport: 'cualquier deporte',
    onlySport: (sport) => `solo ${sport}`,
  },
})

/** "any sport", "swim only", "bike and run", "bike, run and swim". None named is any sport. */
function sportsInWords(sports: WindowSport[] | null): string {
  const words = wordsNow(windowWords)
  const names = wordsNow(planSportInLineWords)
  const [first, ...others] = sports ?? []
  if (first === undefined) return words.anySport
  return others.length === 0
    ? words.onlySport(names[first])
    : listOf([first, ...others].map((one) => names[one]))
}

/**
 * "06:00 to 07:15, any sport", in the language spoken: the times as the server
 * writes them. Call it as a component renders.
 */
export function windowInWords({
  start,
  end,
  sports,
}: AvailabilityWindow): string {
  return wordsNow(windowWords).window(start, end, sportsInWords(sports))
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
