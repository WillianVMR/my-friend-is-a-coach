import type {
  Goal,
  GoalDiscipline,
  TriathlonFormat,
  TriathlonLegs,
} from '../../api/types'
import { formatKilometres } from '../../format'

/**
 * The codes of an event in the screen's words (spec 3.2): its discipline, a
 * triathlon's format and its legs. The Goal section and its form both read
 * them from here.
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
