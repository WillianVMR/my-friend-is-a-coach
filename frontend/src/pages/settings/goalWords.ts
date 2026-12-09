import type {
  Goal,
  GoalDiscipline,
  GoalMarker,
  TriathlonFormat,
  TriathlonLegs,
} from '../../api/types'
import { formatDay, formatKilometres } from '../../format'
import { NAMES, SPOKEN, SPORT_NAMES, written } from './thresholdWords'

/**
 * The codes of a goal in the screen's words (spec 3.2): an event's
 * discipline, a triathlon's format and its legs, and a marker goal's
 * threshold and what is said of it. The Goal section and its forms read them
 * from here.
 */

/** The disciplines, in the order the form offers them. */
export const DISCIPLINE_NAMES: Record<GoalDiscipline, string> = {
  cycling: 'Cycling',
  running: 'Running',
  swimming: 'Swimming',
  triathlon: 'Triathlon',
}

/** A triathlon's formats, the named ones in the server's order, then custom. */
export const FORMAT_NAMES: Record<TriathlonFormat, string> = {
  sprint: 'Sprint',
  olympic: 'Olympic',
  half: 'Half distance',
  full: 'Full distance',
  custom: 'Custom',
}

/** A triathlon's legs in race order, each by the name the screen gives it. */
export const LEG_NAMES: { leg: keyof TriathlonLegs; name: string }[] = [
  { leg: 'swim_km', name: 'Swim' },
  { leg: 'bike_km', name: 'Ride' },
  { leg: 'run_km', name: 'Run' },
]

/** "swim 1.5 km", "ride 40 km", "run 10 km": each leg as the server gives it. */
export const legInWords = (legs: TriathlonLegs) =>
  LEG_NAMES.map(
    ({ leg, name }) => `${name.toLowerCase()} ${formatKilometres(legs[leg])}`,
  )

/** A sport of an event as a sentence names it. */
const SPORT_IN_A_SENTENCE: Record<Goal['not_practiced'][number], string> = {
  bike: 'the bike',
  run: 'the run',
  swim: 'the swim',
}

/**
 * What a line under the event says when its sports are not all the profile's:
 * the sports the server lists, in its order. Null when it lists none.
 */
export function notPracticedSentence(
  sports: Goal['not_practiced'],
): string | null {
  if (sports.length === 0) return null
  const named = sports.map((sport) => SPORT_IN_A_SENTENCE[sport])
  const last = named.pop()!
  const list = named.length === 0 ? last : `${named.join(', ')} and ${last}`
  return `Your profile does not name ${list}. The plan trains the sports of your profile.`
}

/** "3 lighter days before": a B event's lighter days, the number the server gives. */
export const lighterDaysInWords = (days: number) =>
  days === 1 ? '1 lighter day before' : `${days} lighter days before`

/** A goal's sport by the name its group of thresholds has: "Bike". */
export const sportName = (sport: Goal['sports'][number]) => SPORT_NAMES[sport]

/** A marker goal's name, by its threshold: "Raise your FTP". */
export const markerName = (marker: GoalMarker) => `Raise your ${SPOKEN[marker]}`

/** A threshold a marker goal may raise, as the form offers it: "FTP (Bike)". */
export const markerChoice = (
  marker: GoalMarker,
  sport: Goal['sports'][number],
) => `${NAMES[marker]} (${SPORT_NAMES[sport]})`

/** The line under a marker goal's day: what the day means. */
export const TEST_WEEK_HINT =
  'The day names a week: the test is planned in that week, not on that day exactly.'

/** "Test in the week of 25 Jan 2027 to 31 Jan 2027.": the server's days. */
export const testWeekSentence = (first: string, last: string) =>
  `Test in the week of ${formatDay(first)} to ${formatDay(last)}.`

/** "Focus block: 8 weeks, from 7 Dec 2026.": the server's length and day. */
export const focusBlockSentence = (weeks: number, first: string) =>
  `Focus block: ${weeks} weeks, from ${formatDay(first)}.`

/** "Target: 265 W.": the server's number, written as the threshold is. */
export const targetSentence = (marker: GoalMarker, target: number) =>
  `Target: ${written(marker, target)}.`

/** "Now: 248 W.": the athlete's own value in force today, as the server gives it. */
export const nowSentence = (marker: GoalMarker, now: number) =>
  `Now: ${written(marker, now)}.`

/** What is said when the server's verdict is that the target is reached. */
export const REACHED = 'Reached.'

/**
 * What part 1 of step 16 says under a marker goal in force: no plan reads it
 * yet. One constant, so that the part that makes the planner read it removes
 * it in one place.
 */
export const MARKER_NOT_PLANNED =
  'The plan does not read a marker goal yet: it is planned as a base.'
