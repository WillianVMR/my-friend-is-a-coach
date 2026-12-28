import type {
  DraftBrief,
  PlannedSport,
  Weekday,
  WeekBriefSet,
} from '../../api/types'
import { formatDuration, formatNumber, formatPercent } from '../../format'
import { wordsNow, type WordsOf } from '../../words/catalog'
import { WEEKDAY_NAMES } from '../settings/weekdays'
import {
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
 * generated week's brief so, in the language spoken (`briefLinesNow`), and the
 * coach's panel a draft's (step C3 of the coach), in English until the panel
 * is worded (`briefLines`). Every value is the server's.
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

/** What the lines are made of, in one language. */
interface Says {
  part: WordsOf<typeof briefPartWords.en>
  value: WordsOf<typeof briefValueWords.en>
  share: WordsOf<typeof splitShareWords.en>
  brick: WordsOf<typeof brickInLineWords.en>
  sport: WordsOf<typeof planSportInLineWords.en>
  long: WordsOf<typeof longWords.en>
  plan: WordsOf<typeof planWords.en>
  weekday: (weekday: Weekday) => string
  percent: (percent: number) => string
}

const IN_ENGLISH: Says = {
  part: briefPartWords.en,
  value: briefValueWords.en,
  share: splitShareWords.en,
  brick: brickInLineWords.en,
  sport: planSportInLineWords.en,
  long: longWords.en,
  plan: planWords.en,
  weekday: (weekday) => WEEKDAY_NAMES[weekday],
  percent: (percent) => `${percent}%`,
}

const inTheLanguageSpoken = (): Says => ({
  part: wordsNow(briefPartWords),
  value: wordsNow(briefValueWords),
  share: wordsNow(splitShareWords),
  brick: wordsNow(brickInLineWords),
  sport: wordsNow(planSportInLineWords),
  long: wordsNow(longWords),
  plan: wordsNow(planWords),
  weekday: weekdayNow,
  percent: formatPercent,
})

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
export const briefLines = (brief: BriefParts): BriefLine[] =>
  linesOf(brief, IN_ENGLISH)

/** `briefLines` in the language spoken. */
export const briefLinesNow = (brief: BriefParts): BriefLine[] =>
  linesOf(brief, inTheLanguageSpoken())

function linesOf(brief: BriefParts, says: Says): BriefLine[] {
  const lines: BriefLine[] = []
  if (brief.load !== null) {
    lines.push({
      code: 'load',
      name: says.part.load,
      value: formatNumber(brief.load),
    })
  }
  if (brief.split !== null) {
    lines.push({
      code: 'split',
      name: says.part.split,
      value: says.value.shares(
        brief.split.map((one) =>
          says.share[one.sport](says.percent(one.percent)),
        ),
      ),
    })
  }
  if (brief.bricks !== null) {
    lines.push({
      code: 'bricks',
      name: says.part.bricks,
      value:
        brief.bricks.length === 0
          ? says.value.noBrick
          : brief.bricks
              .map((one) => `${says.weekday(one.day)}, ${says.brick[one.kind]}`)
              .join('; '),
    })
  }
  if (brief.days !== null) {
    lines.push({
      code: 'days',
      name: says.part.days,
      value: brief.days
        .map((one) => {
          const sports = one.sports.map((sport) => says.sport[sport])
          return `${says.weekday(one.day)}, ${says.value.sports(sports)}`
        })
        .join('; '),
    })
  }
  if (brief.keys !== null) {
    lines.push({
      code: 'keys',
      name: says.part.keys,
      value:
        brief.keys.length === 0
          ? says.value.noKey
          : brief.keys
              .map((one) =>
                one.level === null
                  ? one.name
                  : `${one.name}, ${says.plan.levelInLine(one.level + 1)}`,
              )
              .join('; '),
    })
  }
  for (const one of brief.long ?? []) {
    lines.push({
      code: `long ${one.sport}`,
      name: says.long[one.sport],
      value: formatDuration(one.seconds),
    })
  }
  return lines
}

/**
 * The names of the parts a brief did not set, in the order of the
 * brief's form, among those a week of the plan's sports has: the split and
 * the bricks only for a plan of more than one sport, the long ride and the
 * long run only for a plan with that sport. `sports` are the plan's sports as
 * the server listed them with the week (`by_sport`), never worked out here.
 */
export const partsLeft = (
  brief: BriefParts,
  sports: PlannedSport[],
): string[] => leftOf(brief, sports, IN_ENGLISH)

/** `partsLeft` in the language spoken. */
export const partsLeftNow = (
  brief: BriefParts,
  sports: PlannedSport[],
): string[] => leftOf(brief, sports, inTheLanguageSpoken())

function leftOf(
  brief: BriefParts,
  sports: PlannedSport[],
  says: Says,
): string[] {
  const several = sports.length > 1
  const longs = brief.long ?? []
  const left: string[] = []
  if (brief.load === null) left.push(says.part.load)
  if (several && brief.split === null) left.push(says.part.split)
  if (several && brief.bricks === null) left.push(says.part.bricks)
  if (brief.days === null) left.push(says.part.days)
  if (brief.keys === null) left.push(says.part.keys)
  for (const sport of ['bike', 'run'] as const) {
    if (sports.includes(sport) && !longs.some((one) => one.sport === sport)) {
      left.push(says.long[sport])
    }
  }
  return left
}
