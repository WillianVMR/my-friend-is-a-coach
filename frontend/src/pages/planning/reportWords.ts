import type {
  LoadUnjudged,
  LoadVerdict,
  MadeFromTemplate,
  ReportClass,
  TemplateChange,
} from '../../api/types'
import { matchWords } from '../calendar/match'
import { unpairedWords } from '../calendar/matchingWords'
import { wordsNow, type WordsOf } from '../../words/catalog'
import { planWords } from './planWords'
import {
  loadUnjudgedWords,
  loadVerdictWords,
  notClassedWords,
} from './reportBlockWords'

/**
 * The weekly report's codes in the screen's words (spec 13.3, stage 4 step
 * 7). Only words: every verdict, number and rule's sentence is the server's.
 * The words themselves are in `reportBlockWords.tsx`, in every language; the
 * constants here are their English.
 */

/** The server's verdict on the week's load, in words. */
export const LOAD_VERDICT_WORDS: Record<LoadVerdict, string> =
  loadVerdictWords.en

/** Why the server gave the week's load no verdict, in words. */
export const LOAD_UNJUDGED_WORDS: Record<LoadUnjudged, string> =
  loadUnjudgedWords.en

/** A session the matching has not classed yet. */
export const NOT_CLASSED = notClassedWords.en.notClassed

/**
 * The class of a planned session of the week judged, in the words the
 * Calendar says it with, in the language spoken: a pair with no class is
 * "Done", as there.
 */
export function classWords(kind: ReportClass | null, carried: boolean): string {
  switch (kind) {
    case 'missed':
      return wordsNow(unpairedWords).missed
    case 'unplanned':
      return wordsNow(unpairedWords).unplanned
    case null:
      return carried ? matchWords(null) : wordsNow(notClassedWords).notClassed
    default:
      return matchWords(kind)
  }
}

/**
 * A template's level now and after, by the server's name for it, or by its
 * id when the server has none: "Short intervals: level 2 to level 3", or one
 * level when it stays.
 */
export const levelsInWords = (change: LevelChange): string =>
  levelsIn(change, planWords.en)

/** `levelsInWords` in the language spoken. */
export const levelsInWordsNow = (change: LevelChange): string =>
  levelsIn(change, wordsNow(planWords))

type LevelChange = Pick<
  TemplateChange | MadeFromTemplate,
  'template_id' | 'name' | 'level' | 'after'
>

// The server's levels are indexes from 0, said from 1.
function levelsIn(
  { template_id, name, level, after }: LevelChange,
  words: WordsOf<typeof planWords.en>,
): string {
  const template = name ?? template_id
  return after === level
    ? words.levelStays(template, level + 1)
    : words.levelMoves(template, level + 1, after + 1)
}
