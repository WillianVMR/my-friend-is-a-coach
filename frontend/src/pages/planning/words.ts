import type {
  BrickKind,
  PlanEventDay,
  BriefBy,
  CommandKind,
  DoubleLeftOut,
  LeftOut,
  PhaseName,
  PlannedSport,
  PlanSession,
  SessionCommand,
  SessionDouble,
  SetBy,
  WeekEvent,
  WeekKind,
} from '../../api/types'
import {
  formatDay,
  formatWeekdayAndDay,
  formatWeekdayInFull,
} from '../../format'
import { shiftDays } from '../calendar/days'
import { WEEKDAY_NAMES } from '../settings/weekdays'

/**
 * The codes of a plan in the screen's words (spec 10.1 and 10.2). Only words:
 * the sentences of a plan are the server's, and are shown as it sends them.
 */

export const PHASE_NAMES: Record<PhaseName, string> = {
  base: 'Base',
  build: 'Build',
  peak: 'Peak',
  taper: 'Taper',
}

export const KIND_NAMES: Record<WeekKind, string> = {
  build: 'Build',
  recovery: 'Recovery',
  taper: 'Taper',
}

/** What gave a week its target load. */
export const SET_BY_NAMES: Record<SetBy, string> = {
  progression: 'The progression',
  ramp: 'The ramp limit',
  ceiling: 'The ceiling',
  brief: "The week's brief",
}

/**
 * The sport of a planned session, as a word beside its title, so that it is
 * read without the colour of its card: Ride, Run, Swim. "Planned ride" on the
 * Calendar and on the session's page takes it in small letters.
 */
export const SESSION_SPORTS: Record<PlannedSport, string> = {
  bike: 'Ride',
  run: 'Run',
  swim: 'Swim',
}

/** One of a plan's sports, as a row of what a week adds up to by sport. */
export const SPORT_NAMES: Record<PlannedSport, string> = {
  bike: 'Bike',
  run: 'Run',
  swim: 'Swim',
}

/**
 * The kinds of brick in words, in race order, as Settings offers them and the
 * plan's screens say them. After a colon they are taken in small letters:
 * "Brick: bike, then run".
 */
export const BRICK_NAMES: Record<BrickKind, string> = {
  bike_run: 'Bike, then run',
  swim_bike: 'Swim, then bike',
  swim_run: 'Swim, then run',
  swim_bike_run: 'Swim, bike, then run',
}

/**
 * A brick asked of the week that the week does not hold: its day and kind in
 * words, then the server's sentence of why. Planning says it of a generated
 * week, the coach's panel of a drafted one (step C3 of the coach).
 */
export const leftOutSentence = ({ day, kind, sentence }: LeftOut) =>
  `${formatWeekdayInFull(day)}’s brick (${BRICK_NAMES[kind].toLowerCase()}) is not in this week. ${sentence}`

/**
 * A double threshold day in words (double-threshold days, stage 3), each read
 * from the server's `double` and `doubles_left_out` alone: the line naming the
 * day's two sessions on Planning, a session's place on the Calendar's card and
 * on Planning ("Double threshold 1 of 2"), its place in a sentence on its page,
 * and a double day left out of a week.
 */
export const DOUBLE_DAY_NAME = 'Double threshold day'

export const doublePlace = ({ session, sessions }: SessionDouble) =>
  `Double threshold ${session} of ${sessions}`

export const doubleSentence = ({ session, sessions }: SessionDouble) =>
  `Session ${session} of ${sessions} of a double threshold day: two threshold sessions on one day, each in its own window.`

export const doublesLeftOutSentence = ({ day, sentence }: DoubleLeftOut) =>
  `${WEEKDAY_NAMES[day]}’s double threshold day is not in this week. ${sentence}`

/** Who filled a generated week's brief, as the heading of what it set. */
export const BRIEF_BY: Record<BriefBy, string> = {
  athlete: "Set by you in this week's brief",
  coach: "Set by the coach in this week's brief",
}

/**
 * A sport's long session, as the brief's form and a generated week name it.
 * The server lists only the sports that have one (the bike and the run).
 */
export const LONG_NAMES: Record<PlannedSport, string> = {
  bike: 'Long ride',
  run: 'Long run',
  swim: 'Long swim',
}

/** A level of a key template, from its index: "Level 1" for the first. */
export const levelName = (index: number) => `Level ${index + 1}`

/**
 * The marks of a planned session, in words and not by colour alone (rulings
 * approved with the plan, step 12 of stage 3). Planning's week, the
 * Calendar's planned card and the page of a planned session all say them
 * from this one list.
 */
export const SESSION_MARKS = {
  manual: 'Changed by hand',
  locked: 'Locked',
  skipped: 'Skipped',
  warned: 'Breaks a rule',
} as const

/**
 * The same marks on the month's small card, short enough to fit its narrowest
 * cell (a ruling of step 12 of stage 3, from looking at it at 60rem): only
 * "Changed by hand" is longer than the cell, and it is "By hand" there.
 */
export const SESSION_MARKS_SHORT: Record<keyof typeof SESSION_MARKS, string> = {
  ...SESSION_MARKS,
  manual: 'By hand',
}

/**
 * The marks a session carries, in the order of `SESSION_MARKS`, each read
 * from the server's own field: `origin`, `locked`, `skipped` and `warned`;
 * the short words when `short`. Nothing is decided here that the server did
 * not say.
 */
export function sessionMarks(
  session: Pick<PlanSession, 'origin' | 'locked' | 'skipped' | 'warned'>,
  short = false,
): string[] {
  const words = short ? SESSION_MARKS_SHORT : SESSION_MARKS
  const marks: string[] = []
  if (session.origin === 'manual') marks.push(words.manual)
  if (session.locked) marks.push(words.locked)
  if (session.skipped) marks.push(words.skipped)
  if (session.warned) marks.push(words.warned)
  return marks
}

/**
 * What a change of a week's History did, a word for each kind of command it
 * holds (step 13 of stage 3). A revert is said otherwise, with the instant of
 * the change it reverts, so it has no word here.
 */
export const CHANGE_KINDS: Record<
  Exclude<CommandKind, 'revert_change'>,
  string
> = {
  move_session: 'Moved',
  swap_sessions: 'Swapped',
  replace_session: 'Replaced',
  resize_session: 'Resized',
  change_level: 'Changed the level',
  skip_session: 'Skipped',
  delete_session: 'Deleted',
  lock_session: 'Locked',
  unlock_session: 'Unlocked',
  add_session: 'Added',
  // A week made again and thresholds applied (step 14 of stage 3, R16).
  regenerate_week: 'Made again',
  apply_threshold: 'Thresholds applied',
}

/**
 * The commands a session takes, as the buttons of its actions on Planning
 * name them (step 12 of stage 3), in the order the server lists them.
 */
export const ACTION_NAMES: Record<SessionCommand, string> = {
  move_session: 'Move',
  swap_sessions: 'Swap with…',
  replace_session: 'Replace',
  resize_session: 'Change length',
  change_level: 'Change level',
  skip_session: 'Skip',
  delete_session: 'Delete',
  lock_session: 'Lock',
  unlock_session: 'Unlock',
}

/**
 * The weekdays of the server's days in words: "Friday", "Saturday and
 * Sunday", three or more that follow each other as "Wednesday to Friday",
 * others with commas and "and". It decides nothing about which days.
 */
function weekdaysInWords(days: string[]): string {
  const names = days.map(formatWeekdayInFull)
  const following =
    days.length >= 3 &&
    days.every(
      (day, index) => index === 0 || shiftDays(days[index - 1]!, 1) === day,
    )
  if (following) return `${names[0]} to ${names[names.length - 1]}`
  if (names.length === 1) return names[0]!
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
}

/**
 * An event of a generated week in words, from the server's `events` alone:
 * "B event on Saturday 20 Mar: its day is kept free, and Wednesday to Friday
 * are lighter days.", "C event on Wednesday 17 Mar: its day is kept free.",
 * "A event on Sunday 28 Mar.", and for a B event in the week after, "B event
 * on Tuesday 23 Mar: Saturday and Sunday are lighter days."
 */
export function weekEventSentence(event: WeekEvent): string {
  const head = `${event.priority} event on ${formatWeekdayAndDay(event.day)}`
  const lighter =
    event.light_days.length === 0
      ? null
      : `${weekdaysInWords(event.light_days)} ${
          event.light_days.length === 1
            ? 'is a lighter day'
            : 'are lighter days'
        }`
  // An A event's day is not closed: its week is the taper's.
  if (event.priority === 'A') return `${head}.`
  if (!event.in_week)
    return lighter === null ? `${head}.` : `${head}: ${lighter}.`
  const free = `${head}: its day is kept free`
  return lighter === null ? `${free}.` : `${free}, and ${lighter}.`
}

/**
 * An event a plan read besides its own A event, as the outline lists it: "B
 * event on 20 Mar 2027 (3 lighter days)", "C event on 17 Mar 2027". The
 * number is the server's.
 */
export function planEventInWords(event: PlanEventDay): string {
  const head = `${event.priority} event on ${formatDay(event.day)}`
  if (event.priority !== 'B') return head
  return `${head} (${event.light_days} ${event.light_days === 1 ? 'lighter day' : 'lighter days'})`
}
