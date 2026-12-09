import type { DraftBrief, PlannedSport, WeekBriefSet } from '../../api/types'
import { formatDuration, formatNumber } from '../../format'
import { WEEKDAY_NAMES } from '../settings/weekdays'
import { BRICK_NAMES, LONG_NAMES, SPORT_NAMES, levelName } from './words'

/**
 * A week's brief in lines, one for each part it set, in the words and the
 * order of the brief's form (the week brief, stage 3). Planning lists a
 * generated week's brief so, and the coach's panel a draft's (step C3 of the
 * coach), from the same function. Every value is the server's.
 */

/** The parts of a brief, as a generated week's and a coach's draft both hold them. */
export type BriefParts = Pick<
  WeekBriefSet,
  'load' | 'split' | 'bricks' | 'days' | 'keys' | 'long'
>

/** A line of a brief: the part's name and what it set. */
export interface BriefLine {
  name: string
  value: string
}

/** A coach's draft's brief as the parts Planning lists: its long sessions' lengths are named otherwise. */
export function partsOfDraft(brief: DraftBrief): BriefParts {
  return {
    load: brief.load,
    split: brief.split,
    bricks: brief.bricks,
    days: brief.days,
    keys: brief.keys,
    long:
      brief.long === null
        ? null
        : brief.long.map((one) => ({
            sport: one.sport,
            seconds: one.length_seconds,
          })),
  }
}

/** The days of a brief's sports by day, each with its sports in small letters. */
const daySports = (sports: PlannedSport[]) =>
  sports.map((sport) => SPORT_NAMES[sport].toLowerCase()).join(' and ')

/** One line for each part the brief set, in the order of the brief's form. */
export function briefLines(brief: BriefParts): BriefLine[] {
  const lines: BriefLine[] = []
  if (brief.load !== null) {
    lines.push({ name: 'Load', value: formatNumber(brief.load) })
  }
  if (brief.split !== null) {
    lines.push({
      name: 'Split',
      value: brief.split
        .map((one) => `${SPORT_NAMES[one.sport]} ${one.percent}%`)
        .join(', '),
    })
  }
  if (brief.bricks !== null) {
    lines.push({
      name: 'Bricks',
      value:
        brief.bricks.length === 0
          ? 'no brick'
          : brief.bricks
              .map(
                (one) =>
                  `${WEEKDAY_NAMES[one.day]}, ${BRICK_NAMES[one.kind].toLowerCase()}`,
              )
              .join('; '),
    })
  }
  if (brief.days !== null) {
    lines.push({
      name: 'Sports by day',
      value: brief.days
        .map((one) => `${WEEKDAY_NAMES[one.day]}, ${daySports(one.sports)}`)
        .join('; '),
    })
  }
  if (brief.keys !== null) {
    lines.push({
      name: 'Key sessions',
      value:
        brief.keys.length === 0
          ? 'none'
          : brief.keys
              .map((one) =>
                one.level === null
                  ? one.name
                  : `${one.name}, ${levelName(one.level).toLowerCase()}`,
              )
              .join('; '),
    })
  }
  for (const one of brief.long ?? []) {
    lines.push({
      name: LONG_NAMES[one.sport],
      value: formatDuration(one.seconds),
    })
  }
  return lines
}

/**
 * The names of the parts a brief left to the methodology, in the order of the
 * brief's form, among those a week of the plan's sports has: the split and
 * the bricks only for a plan of more than one sport, the long ride and the
 * long run only for a plan with that sport. `sports` are the plan's sports as
 * the server listed them with the week (`by_sport`), never worked out here.
 */
export function partsLeft(brief: BriefParts, sports: PlannedSport[]): string[] {
  const several = sports.length > 1
  const longs = brief.long ?? []
  const left: string[] = []
  if (brief.load === null) left.push('Load')
  if (several && brief.split === null) left.push('Split')
  if (several && brief.bricks === null) left.push('Bricks')
  if (brief.days === null) left.push('Sports by day')
  if (brief.keys === null) left.push('Key sessions')
  for (const sport of ['bike', 'run'] as const) {
    if (sports.includes(sport) && !longs.some((one) => one.sport === sport)) {
      left.push(LONG_NAMES[sport])
    }
  }
  return left
}
