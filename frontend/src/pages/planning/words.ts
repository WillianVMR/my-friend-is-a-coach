import type {
  BrickKind,
  PlanEvent,
  PlanEventDay,
  BriefBy,
  ChangeKind,
  DoubleLeftOut,
  DriftField,
  DriftKind,
  GoalMarker,
  LeftOut,
  NamedTriathlonFormat,
  PhaseName,
  PlanMarkerGoal,
  PlanPhase,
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
import { SPORT_IN_A_SENTENCE } from '../settings/goalWords'
import { SPOKEN } from '../settings/thresholdWords'
import { WEEKDAY_NAMES } from '../settings/weekdays'
import { wordsNow } from '../../words/catalog'
import {
  brickWords,
  doubleDayWords,
  driftFieldWords,
  outsideWords,
  sessionMarkShortWords,
  sessionMarkWords,
  sessionSportWords,
} from './sessionWords'

/**
 * The codes of a plan in the screen's words (spec 10.1 and 10.2). Only words:
 * the sentences of a plan are the server's, and are shown as it sends them.
 *
 * They are English, whatever language is spoken: Planning is not worded in the
 * others yet. What the Calendar's pages say of a session too is worded, in
 * `sessionWords.ts`: a component reads it there with `useWords`, and the
 * functions here whose names end in `Now` say it in the language spoken.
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

/**
 * What gave a week its target load: the name of the figure, and what stands
 * beside it or after "set by" in a sentence, so in small letters. The limit
 * on fitness gain is the methodology's rule, which Settings lists; the most
 * the availability holds is the load of the heaviest week that can be built
 * in it (spec 10.2).
 */
export const SET_BY_LABEL = 'Target load set by'

export const SET_BY_NAMES: Record<SetBy, string> = {
  progression: "the plan's progression",
  ramp: 'the limit on fitness gain',
  ceiling: 'the most your availability holds',
  brief: "this week's brief",
}

/** Words that stand alone, in a figure or a cell: with a capital. */
export const standingAlone = (words: string) =>
  words.charAt(0).toUpperCase() + words.slice(1)

/**
 * The sport of a planned session, as a word beside its title, so that it is
 * read without the colour of its card: Ride, Run, Swim. "Planned ride" on the
 * Calendar and on the session's page takes it in small letters.
 */
export const SESSION_SPORTS: Record<PlannedSport, string> = sessionSportWords.en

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
export const BRICK_NAMES: Record<BrickKind, string> = brickWords.en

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
  doubleDayWords.en.place(session, sessions)

export const doubleSentence = ({ session, sessions }: SessionDouble) =>
  doubleDayWords.en.sentence(session, sessions)

/** `doublePlace` in the language spoken. */
export const doublePlaceNow = ({ session, sessions }: SessionDouble) =>
  wordsNow(doubleDayWords).place(session, sessions)

/** `doubleSentence` in the language spoken. */
export const doubleSentenceNow = ({ session, sessions }: SessionDouble) =>
  wordsNow(doubleDayWords).sentence(session, sessions)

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

/**
 * A key template as the brief's form names it: "(long session)" after the
 * name of one the server marks as its sport's long session (long distance,
 * stage 3).
 */
export const keyTemplateName = ({
  name,
  long,
}: {
  name: string
  long: boolean
}) => (long ? `${name} (long session)` : name)

/**
 * The distance a plan was made for, as its Made from says it: the format whose
 * key sessions it took (long distance, stage 3).
 */
export const MADE_FOR_DISTANCE: Record<NamedTriathlonFormat, string> = {
  sprint: 'Key sessions for the sprint distance.',
  olympic: 'Key sessions for the Olympic distance.',
  half: 'Key sessions for the half distance.',
  full: 'Key sessions for the full distance.',
}

/** A level of a key template, from its index: "Level 1" for the first. */
export const levelName = (index: number) => `Level ${index + 1}`

/**
 * The marks of a planned session, in words and not by colour alone (rulings
 * approved with the plan, step 12 of stage 3). Planning's week, the
 * Calendar's planned card and the page of a planned session all say them
 * from this one list. The fifth, "Edited outside", is a session whose event
 * the check for outside edits found changed or missing in Intervals.icu
 * (spec 14.4, decided by the athlete on 2026-12-09, step 21 of stage 3).
 * The sixth, "Written by the coach", is a session the coach wrote, which has
 * no template (step C4 of the coach).
 */
export const SESSION_MARKS = sessionMarkWords.en

type MarkWords = Record<keyof typeof SESSION_MARKS, string>

/**
 * The same marks on the month's small card, short enough to fit its narrowest
 * cell (a ruling of step 12 of stage 3, from looking at it at 60rem): only
 * "Changed by hand" is longer than the cell, and it is "By hand" there.
 * "Edited outside" is narrower than "Changed by hand" and is kept whole (a
 * ruling of step 21 of stage 3, to be looked at at 60rem; "Edited out" if it
 * does not fit). "Written by the coach" is "By the coach" there, as "By hand"
 * (step C4 of the coach).
 */
export const SESSION_MARKS_SHORT: MarkWords = sessionMarkShortWords.en

type Marked = Pick<
  PlanSession,
  'origin' | 'locked' | 'skipped' | 'warned' | 'edited_outside' | 'written'
>

/**
 * The marks a session carries, in the order of `SESSION_MARKS`, each read
 * from the server's own field: `origin`, `locked`, `skipped`, `warned`,
 * `edited_outside` not being null and `written`; the short words when `short`. Nothing is
 * decided here that the server did not say.
 */
export function sessionMarks(session: Marked, short = false): string[] {
  return marksOf(session, short ? SESSION_MARKS_SHORT : SESSION_MARKS)
}

/** `sessionMarks` in the language spoken. */
export function sessionMarksNow(session: Marked, short = false): string[] {
  return marksOf(
    session,
    wordsNow(short ? sessionMarkShortWords : sessionMarkWords),
  )
}

function marksOf(session: Marked, words: MarkWords): string[] {
  const marks: string[] = []
  if (session.origin === 'manual') marks.push(words.manual)
  if (session.locked) marks.push(words.locked)
  if (session.skipped) marks.push(words.skipped)
  if (session.warned) marks.push(words.warned)
  if (session.edited_outside !== null) marks.push(words.outside)
  if (session.written) marks.push(words.written)
  return marks
}

/**
 * What can differ of a session's event edited outside, in words, as they
 * stand inside a sentence (step 21 of stage 3). The server names them in a
 * fixed order, and the sentence keeps it.
 */
export const DRIFT_FIELDS: Record<DriftField, string> = driftFieldWords.en

/**
 * What the check for outside edits found of a session's event, in one
 * sentence, from the server's `kind` and `fields` alone (step 21 of stage 3).
 * The screen compares nothing: what differs is the server's. In the language
 * spoken: only `OutsideAnswers` says it, which is worded.
 */
export function outsideSentence({
  kind,
  fields,
}: {
  kind: DriftKind
  fields: DriftField[]
}): string {
  const words = wordsNow(outsideWords)
  switch (kind) {
    case 'differs': {
      const names = wordsNow(driftFieldWords)
      return words.differs(fields.map((field) => names[field]))
    }
    case 'missing':
      return words.missing
  }
}

/**
 * What a change of a week's History did, a word for each kind of command it
 * holds (step 13 of stage 3). A revert is said otherwise, with the instant of
 * the change it reverts, so it has no word here.
 */
export const CHANGE_KINDS: Record<
  Exclude<ChangeKind, 'revert_change'>,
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
  // The coach's sessions the athlete used from a draft (step C4 of the coach).
  write_sessions: "Used the coach's sessions",
}

/**
 * Who drafted a change of a week's History that the athlete confirmed (step 8
 * of stage 4): the coach, or the rules that adapt the week under way. The
 * athlete's own change says nothing of who.
 */
export const DRAFTED_BY: Record<'coach' | 'engine', string> = {
  coach: 'Drafted by the coach.',
  engine: 'Proposed by the rules.',
}

/** Whose brief a plan of a week's History was made with (step 8 of stage 4). */
export const PLAN_BRIEF_BY: Record<BriefBy, string> = {
  athlete: 'Made with your brief.',
  coach: "Made with the coach's brief.",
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

/**
 * An A event after the plan's own, which the plan does not plan yet, as the
 * outline names it (step 17 of stage 3, part 1): "Later: Made-up Autumn
 * Classic, 18 Apr 2027, not planned yet." The name and the day are the
 * server's.
 */
export const laterEventInWords = ({ name, day }: PlanEvent): string =>
  `Later: ${name}, ${formatDay(day)}, not planned yet.`

/** What the outline says of a marker goal after its opening word. */
function markerGoalWords({
  marker,
  block_first_day,
  test_week_first_day,
  test_week_last_day,
}: PlanMarkerGoal): string {
  return `raise your ${SPOKEN[marker]}. Focus block from ${formatDay(block_first_day)} to ${formatDay(test_week_last_day)}, test in the week of ${formatDay(test_week_first_day)}.`
}

/**
 * The marker goal a plan read, as the outline says it in place of an event
 * (step 16 of stage 3, part 2): "Goal: raise your FTP. Focus block from 4 Jan
 * 2027 to 28 Feb 2027, test in the week of 22 Feb 2027." The threshold in the
 * words Settings says a marker goal with; the three days are the server's.
 */
export const planMarkerSentence = (goal: PlanMarkerGoal): string =>
  `Goal: ${markerGoalWords(goal)}`

/**
 * The marker goal a plan read beside its own A event, as the outline says it
 * in a line of its own after the event's (step 17 of stage 3, part 2):
 * "Marker goal: raise your FTP. Focus block from 4 Jan 2027 to 28 Feb 2027,
 * test in the week of 22 Feb 2027." The words of `planMarkerSentence` after
 * its first word; the three days are the server's.
 */
export const planMarkerBesideEventSentence = (goal: PlanMarkerGoal): string =>
  `Marker goal: ${markerGoalWords(goal)}`

/**
 * A phase by its name, and its focus when the server gives one: "Base",
 * "Base, focus on the bike".
 */
export const phaseInWords = ({
  name,
  focus,
}: Pick<PlanPhase, 'name' | 'focus'>) =>
  focus === null
    ? PHASE_NAMES[name]
    : `${PHASE_NAMES[name]}, focus on ${SPORT_IN_A_SENTENCE[focus]}`

/** A generated week in its plan's focus block, from the server's `focus`: "Focus: the bike." */
export const weekFocusSentence = (sport: PlannedSport) =>
  `Focus: ${SPORT_IN_A_SENTENCE[sport]}.`

/** A marker goal's threshold test by its marker, as a sentence names it. */
export const TEST_NAMES: Record<GoalMarker, string> = {
  ftp: 'FTP test',
  threshold_pace: 'threshold pace test',
  css: 'CSS test',
}

/**
 * A generated week that holds its plan's test, from the server's `test` and
 * its `planned`: "Test week: FTP test."
 */
export const testWeekLine = (marker: GoalMarker) =>
  `Test week: ${TEST_NAMES[marker]}.`
