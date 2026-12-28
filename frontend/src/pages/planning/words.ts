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
  Weekday,
  WeekEvent,
  WeekKind,
} from '../../api/types'
import { formatWeekdayInFull } from '../../format'
import { shiftDays } from '../calendar/days'
import { WEEKDAY_NAMES } from '../settings/weekdays'
import { wordsNow, type WordsOf } from '../../words/catalog'
import { listOf } from '../../words/intl'
import { actionWords } from './editorWords'
import {
  briefByWords,
  brickInLineWords,
  longWords,
  madeForDistanceWords,
  markerGoalWords,
  phaseFocusWords,
  phaseWords,
  planSportWords,
  planWords,
  raiseMarkerWords,
  setByWords,
  testWords,
  weekEventWords,
  weekFocusWords,
  weekKindWords,
} from './planWords'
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
 * They are English, whatever language is spoken, for the pages not worded in
 * the others yet: Settings, the coach's cards, and the history and the report
 * of Planning. Their words are in `planWords.ts`, `sessionWords.ts` and
 * `editorWords.ts`, in every language: a component of a worded page reads a
 * map there with `useWords`, and calls the functions here whose names end in
 * `Now`. Days and numbers are written by `format.ts`, in the language spoken,
 * in both.
 */

export const PHASE_NAMES: Record<PhaseName, string> = phaseWords.en

export const KIND_NAMES: Record<WeekKind, string> = weekKindWords.en

/**
 * What gave a week its target load: the name of the figure, and what stands
 * beside it or after "set by" in a sentence, so in small letters. The limit
 * on fitness gain is the methodology's rule, which Settings lists; the most
 * the availability holds is the load of the heaviest week that can be built
 * in it (spec 10.2).
 */
export const SET_BY_LABEL = planWords.en.setBy

export const SET_BY_NAMES: Record<SetBy, string> = setByWords.en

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
export const SPORT_NAMES: Record<PlannedSport, string> = planSportWords.en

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
  planWords.en.brickLeftOut(
    formatWeekdayInFull(day),
    brickInLineWords.en[kind],
    sentence,
  )

/** `leftOutSentence` in the language spoken. */
export const leftOutSentenceNow = ({ day, kind, sentence }: LeftOut) =>
  wordsNow(planWords).brickLeftOut(
    formatWeekdayInFull(day),
    wordsNow(brickInLineWords)[kind],
    sentence,
  )

/** A Monday to a Sunday of no meaning, for the name of a weekday known by its code alone. */
const A_DAY: Record<Weekday, string> = {
  mon: '2024-01-01',
  tue: '2024-01-02',
  wed: '2024-01-03',
  thu: '2024-01-04',
  fri: '2024-01-05',
  sat: '2024-01-06',
  sun: '2024-01-07',
}

/**
 * A weekday of the server's by its code, in the language spoken, as it stands
 * inside a line: "Monday", "segunda-feira". `standingAlone` gives it a capital.
 */
export const weekdayNow = (weekday: Weekday): string =>
  formatWeekdayInFull(A_DAY[weekday])

/**
 * A double threshold day in words (double-threshold days, stage 3), each read
 * from the server's `double` and `doubles_left_out` alone: the line naming the
 * day's two sessions on Planning, a session's place on the Calendar's card and
 * on Planning ("Double threshold 1 of 2"), its place in a sentence on its page,
 * and a double day left out of a week.
 */
export const DOUBLE_DAY_NAME = planWords.en.doubleDay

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
  planWords.en.doubleLeftOut(WEEKDAY_NAMES[day], sentence)

/** `doublesLeftOutSentence` in the language spoken. */
export const doublesLeftOutSentenceNow = ({ day, sentence }: DoubleLeftOut) =>
  wordsNow(planWords).doubleLeftOut(weekdayNow(day), sentence)

/** Who filled a generated week's brief, as the heading of what it set. */
export const BRIEF_BY: Record<BriefBy, string> = briefByWords.en

/**
 * A sport's long session, as the brief's form and a generated week name it.
 * The server lists only the sports that have one (the bike and the run).
 */
export const LONG_NAMES: Record<PlannedSport, string> = longWords.en

/**
 * A key template as the brief's form names it: "(long session)" after the
 * name of one the server marks as its sport's long session (long distance,
 * stage 3).
 */
export const keyTemplateName = ({ name, long }: NamedTemplate) =>
  long ? planWords.en.longTemplate(name) : name

/** `keyTemplateName` in the language spoken; the name is the server's. */
export const keyTemplateNameNow = ({ name, long }: NamedTemplate) =>
  long ? wordsNow(planWords).longTemplate(name) : name

type NamedTemplate = { name: string; long: boolean }

/**
 * The distance a plan was made for, as its Made from says it: the format whose
 * key sessions it took (long distance, stage 3).
 */
export const MADE_FOR_DISTANCE: Record<NamedTriathlonFormat, string> =
  madeForDistanceWords.en

/** A level of a key template, from its index: "Level 1" for the first. */
export const levelName = (index: number) => planWords.en.level(index + 1)

/** `levelName` in the language spoken. */
export const levelNameNow = (index: number) =>
  wordsNow(planWords).level(index + 1)

/** The same inside a line, in the language spoken: "level 1" for the first. */
export const levelInLineNow = (index: number) =>
  wordsNow(planWords).levelInLine(index + 1)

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

/** A mark by its code, the name of its entry. */
export type SessionMark = keyof typeof SESSION_MARKS

type MarkWords = Record<SessionMark, string>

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

const marksOf = (session: Marked, words: MarkWords): string[] =>
  sessionMarkCodes(session).map((mark) => words[mark])

/** The same marks by their codes, for a list that keys them and words each by `sessionMarkWords`. */
export function sessionMarkCodes(session: Marked): SessionMark[] {
  const marks: SessionMark[] = []
  if (session.origin === 'manual') marks.push('manual')
  if (session.locked) marks.push('locked')
  if (session.skipped) marks.push('skipped')
  if (session.warned) marks.push('warned')
  if (session.edited_outside !== null) marks.push('outside')
  if (session.written) marks.push('written')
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
 * name them (step 12 of stage 3), in the order the server lists them. The
 * buttons read `actionWords`.
 */
export const ACTION_NAMES: Record<SessionCommand, string> = actionWords.en

/** How a language says several weekdays: a run of them, and a list. */
interface SaysDays {
  fromTo: (first: string, last: string) => string
  list: (names: string[]) => string
}

const DAYS_IN_ENGLISH: SaysDays = {
  fromTo: planWords.en.fromTo,
  // By hand, since `listOf` joins as the language spoken does.
  list: (names) =>
    names.length < 2
      ? names.join('')
      : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`,
}

/**
 * The weekdays of the server's days in words: "Friday", "Saturday and
 * Sunday", three or more that follow each other as "Wednesday to Friday",
 * others with commas and "and". It decides nothing about which days.
 */
function weekdaysInWords(days: string[], says: SaysDays): string {
  const names = days.map(formatWeekdayInFull)
  const following =
    days.length >= 3 &&
    days.every(
      (day, index) => index === 0 || shiftDays(days[index - 1]!, 1) === day,
    )
  return following
    ? says.fromTo(names[0]!, names[names.length - 1]!)
    : says.list(names)
}

/**
 * An event of a generated week in words, from the server's `events` alone:
 * "B event on Saturday 20 Mar: its day is kept free, and Wednesday to Friday
 * are lighter days.", "C event on Wednesday 17 Mar: its day is kept free.",
 * "A event on Sunday 28 Mar.", and for a B event in the week after, "B event
 * on Tuesday 23 Mar: Saturday and Sunday are lighter days."
 */
export const weekEventSentence = (event: WeekEvent): string =>
  eventSentence(event, weekEventWords.en, DAYS_IN_ENGLISH)

/** `weekEventSentence` in the language spoken. */
export const weekEventSentenceNow = (event: WeekEvent): string =>
  eventSentence(event, wordsNow(weekEventWords), {
    fromTo: wordsNow(planWords).fromTo,
    list: listOf,
  })

function eventSentence(
  { priority, day, in_week, light_days }: WeekEvent,
  words: WordsOf<typeof weekEventWords.en>,
  says: SaysDays,
): string {
  // An A event's day is not closed: its week is the taper's.
  if (priority === 'A') return words.alone(priority, day)
  if (light_days.length === 0) {
    return in_week ? words.free(priority, day) : words.alone(priority, day)
  }
  const lighter = weekdaysInWords(light_days, says)
  return in_week
    ? words.freeAndLighter(priority, day, lighter, light_days.length)
    : words.lighter(priority, day, lighter, light_days.length)
}

/** The sentences of a plan, in one language. */
type PlanWords = WordsOf<typeof planWords.en>

/**
 * An event a plan read besides its own A event, as the outline lists it: "B
 * event on 20 Mar 2027 (3 lighter days)", "C event on 17 Mar 2027". The
 * number is the server's.
 */
export const planEventInWords = (event: PlanEventDay): string =>
  eventOfPlan(event, planWords.en)

/** `planEventInWords` in the language spoken. */
export const planEventInWordsNow = (event: PlanEventDay): string =>
  eventOfPlan(event, wordsNow(planWords))

const eventOfPlan = (
  { priority, day, light_days }: PlanEventDay,
  words: PlanWords,
): string =>
  priority === 'B'
    ? words.eventWithLighterDays(priority, day, light_days)
    : words.event(priority, day)

/**
 * An A event after the plan's own, which the plan does not plan yet, as the
 * outline names it (step 17 of stage 3, part 1): "Later: Made-up Autumn
 * Classic, 18 Apr 2027, not planned yet." The name and the day are the
 * server's.
 */
export const laterEventInWords = ({ name, day }: PlanEvent): string =>
  planWords.en.later(name, day)

/** `laterEventInWords` in the language spoken. */
export const laterEventInWordsNow = ({ name, day }: PlanEvent): string =>
  wordsNow(planWords).later(name, day)

/** What a marker goal's sentence takes: what it asks, in words, and the server's three days. */
const markerValues = (
  goal: PlanMarkerGoal,
  raise: Record<GoalMarker, string>,
): [raise: string, first: string, last: string, test: string] => [
  raise[goal.marker],
  goal.block_first_day,
  goal.test_week_last_day,
  goal.test_week_first_day,
]

/**
 * The marker goal a plan read, as the outline says it in place of an event
 * (step 16 of stage 3, part 2): "Goal: raise your FTP. Focus block from 4 Jan
 * 2027 to 28 Feb 2027, test in the week of 22 Feb 2027." The three days are
 * the server's.
 */
export const planMarkerSentence = (goal: PlanMarkerGoal): string =>
  markerGoalWords.en.alone(...markerValues(goal, raiseMarkerWords.en))

/** `planMarkerSentence` in the language spoken. */
export const planMarkerSentenceNow = (goal: PlanMarkerGoal): string =>
  wordsNow(markerGoalWords).alone(
    ...markerValues(goal, wordsNow(raiseMarkerWords)),
  )

/**
 * The marker goal a plan read beside its own A event, as the outline says it
 * in a line of its own after the event's (step 17 of stage 3, part 2):
 * "Marker goal: raise your FTP. Focus block from 4 Jan 2027 to 28 Feb 2027,
 * test in the week of 22 Feb 2027." The three days are the server's.
 */
export const planMarkerBesideEventSentence = (goal: PlanMarkerGoal): string =>
  markerGoalWords.en.besideEvent(...markerValues(goal, raiseMarkerWords.en))

/** `planMarkerBesideEventSentence` in the language spoken. */
export const planMarkerBesideEventSentenceNow = (
  goal: PlanMarkerGoal,
): string =>
  wordsNow(markerGoalWords).besideEvent(
    ...markerValues(goal, wordsNow(raiseMarkerWords)),
  )

type PhaseWithFocus = Pick<PlanPhase, 'name' | 'focus'>

/**
 * A phase by its name, and its focus when the server gives one: "Base",
 * "Base, focus on the bike".
 */
export const phaseInWords = ({ name, focus }: PhaseWithFocus): string =>
  focus === null
    ? phaseWords.en[name]
    : phaseFocusWords.en[focus](phaseWords.en[name])

/** `phaseInWords` in the language spoken. */
export const phaseInWordsNow = ({ name, focus }: PhaseWithFocus): string => {
  const phase = wordsNow(phaseWords)[name]
  return focus === null ? phase : wordsNow(phaseFocusWords)[focus](phase)
}

/** A generated week in its plan's focus block, from the server's `focus`: "Focus: the bike." */
export const weekFocusSentence = (sport: PlannedSport): string =>
  weekFocusWords.en[sport]

/** `weekFocusSentence` in the language spoken. */
export const weekFocusSentenceNow = (sport: PlannedSport): string =>
  wordsNow(weekFocusWords)[sport]

/** A marker goal's threshold test by its marker, as a sentence names it. */
export const TEST_NAMES: Record<GoalMarker, string> = testWords.en

/**
 * A generated week that holds its plan's test, from the server's `test` and
 * its `planned`: "Test week: FTP test."
 */
export const testWeekLine = (marker: GoalMarker) =>
  planWords.en.testWeek(testWords.en[marker])

/** `testWeekLine` in the language spoken. */
export const testWeekLineNow = (marker: GoalMarker) =>
  wordsNow(planWords).testWeek(wordsNow(testWords)[marker])
