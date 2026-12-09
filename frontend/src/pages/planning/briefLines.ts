import type { PlannedSport, WeekBriefSet } from '../../api/types'
import { formatDuration, formatNumber } from '../../format'
import { WEEKDAY_NAMES } from '../settings/weekdays'
import { BRICK_NAMES, LONG_NAMES, SPORT_NAMES, levelName } from './words'

/**
 * A week's brief in lines, one for each part it set, in the words and the
 * order of the brief's form (the week brief, stage 3). Every value is the
 * server's.
 */

/** The parts of a brief that are listed: all but who filled it and why. */
export type BriefParts = Pick<
  WeekBriefSet,
  'load' | 'split' | 'bricks' | 'days' | 'keys' | 'long'
>

/** A line of a brief: the part's name and what it set. */
export interface BriefLine {
  name: string
  value: string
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
