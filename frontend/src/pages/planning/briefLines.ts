import type { DraftBrief, PlannedSport, WeekBriefSet } from '../../api/types'
import { formatDuration, formatNumber, formatPercent } from '../../format'
import { wordsNow } from '../../words/catalog'
import {
  briefPartInLineWords,
  briefPartWords,
  briefValueWords,
  splitShareWords,
} from './briefLineWords'
import {
  brickInLineWords,
  longWords,
  planSportInLineWords,
  planWords,
} from './planWords'
import { weekdayNow } from './words'

/**
 * A week's brief in lines, one for each part it set, in the words and the
 * order of the brief's form (the week brief, stage 3). Planning lists a
 * generated week's brief so, and the coach's panel a draft's (step C3 of the
 * coach). Every value is the server's.
 */

/** The parts of a brief, as a generated week's and a coach's draft both hold them. */
export type BriefParts = Pick<
  WeekBriefSet,
  'load' | 'split' | 'bricks' | 'days' | 'keys' | 'long'
>

/** A line of a brief: the part's code, its name and what it set. */
export interface BriefLine {
  code: string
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

/**
 * The shares of a split in one line, in the language spoken, each percentage
 * as its caller wrote it: "Bike 50%, Run 30%, Swim 20%", "bike 50%, corrida
 * 30% e natação 20%". `standingAlone` gives it a capital where it begins.
 */
export const splitInWordsNow = (
  split: { sport: PlannedSport; percent: string }[],
): string => {
  const share = wordsNow(splitShareWords)
  return wordsNow(briefValueWords).shares(
    split.map((one) => share[one.sport](one.percent)),
  )
}

/** One line for each part the brief set, in the order of the brief's form. */
export function briefLinesNow(brief: BriefParts): BriefLine[] {
  const part = wordsNow(briefPartWords)
  const value = wordsNow(briefValueWords)
  const share = wordsNow(splitShareWords)
  const brick = wordsNow(brickInLineWords)
  const sportName = wordsNow(planSportInLineWords)
  const long = wordsNow(longWords)
  const { levelInLine } = wordsNow(planWords)
  const lines: BriefLine[] = []
  if (brief.load !== null) {
    lines.push({
      code: 'load',
      name: part.load,
      value: formatNumber(brief.load),
    })
  }
  if (brief.split !== null) {
    lines.push({
      code: 'split',
      name: part.split,
      value: value.shares(
        brief.split.map((one) => share[one.sport](formatPercent(one.percent))),
      ),
    })
  }
  if (brief.bricks !== null) {
    lines.push({
      code: 'bricks',
      name: part.bricks,
      value:
        brief.bricks.length === 0
          ? value.noBrick
          : brief.bricks
              .map((one) => `${weekdayNow(one.day)}, ${brick[one.kind]}`)
              .join('; '),
    })
  }
  if (brief.days !== null) {
    lines.push({
      code: 'days',
      name: part.days,
      value: brief.days
        .map((one) => {
          const sports = one.sports.map((sport) => sportName[sport])
          return `${weekdayNow(one.day)}, ${value.sports(sports)}`
        })
        .join('; '),
    })
  }
  if (brief.keys !== null) {
    lines.push({
      code: 'keys',
      name: part.keys,
      value:
        brief.keys.length === 0
          ? value.noKey
          : brief.keys
              .map((one) =>
                one.level === null
                  ? one.name
                  : `${one.name}, ${levelInLine(one.level + 1)}`,
              )
              .join('; '),
    })
  }
  for (const one of brief.long ?? []) {
    lines.push({
      code: `long ${one.sport}`,
      name: long[one.sport],
      value: formatDuration(one.seconds),
    })
  }
  return lines
}

/**
 * The names of the parts a brief did not set, as they stand inside a line, in
 * the order of the brief's form, among those a week of the plan's sports has:
 * the split and the bricks only for a plan of more than one sport, the long
 * ride and the long run only for a plan with that sport. `sports` are the
 * plan's sports as the server listed them with the week (`by_sport`), never
 * worked out here.
 */
export function partsLeftNow(
  brief: BriefParts,
  sports: PlannedSport[],
): string[] {
  const words = wordsNow(briefPartInLineWords)
  const several = sports.length > 1
  const longs = brief.long ?? []
  const left: string[] = []
  if (brief.load === null) left.push(words.load)
  if (several && brief.split === null) left.push(words.split)
  if (several && brief.bricks === null) left.push(words.bricks)
  if (brief.days === null) left.push(words.days)
  if (brief.keys === null) left.push(words.keys)
  for (const sport of ['bike', 'run'] as const) {
    if (sports.includes(sport) && !longs.some((one) => one.sport === sport)) {
      left.push(words[sport])
    }
  }
  return left
}
