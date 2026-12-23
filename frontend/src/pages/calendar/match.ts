import type { Calendar, CalendarMatch, MatchKind } from '../../api/types'
import { formatShare } from '../../format'
import { wordsNow } from '../../words/catalog'
import {
  matchClassShortWords,
  matchClassWords,
  unpairedWords,
} from './matchingWords'

/**
 * What a planned session and the activity that carried it out are called on
 * screen (spec 13.1, stage 4 step 2). The class of a pair is the server's
 * verdict; these are only its words, one fixed word per class, and every
 * screen says them from here.
 *
 * The three constants are the English, whatever language is spoken, for the
 * weekly report, which is not worded in the others yet. The Calendar's pages
 * ask `matchWords`, and `unpairedWords` (`matchingWords.ts`) for the other two.
 */
export const MATCH_WORDS: Record<MatchKind | 'none', string> =
  matchClassWords.en

/** A planned session no activity carried out, as the server says. */
export const MISSED = unpairedWords.en.missed

/** An activity of no planned session, as the server says. */
export const UNPLANNED = unpairedWords.en.unplanned

/**
 * The words of a pair's class in the language spoken, short ones for the
 * month's narrow cell; null is a pair with no ratio.
 */
export function matchWords(kind: MatchKind | null, short = false): string {
  return wordsNow(short ? matchClassShortWords : matchClassWords)[
    kind ?? 'none'
  ]
}

/** A ratio of the server's as a percent, or nothing when it gave none. */
export function ratioWords(ratio: number | null): string | null {
  return ratio === null ? null : formatShare(ratio)
}

/**
 * What the Calendar's answer says of its cards, looked up by id: the pair a
 * planned session or an activity is in, and whether it is missed or
 * unplanned. Nothing is worked out here; the answer's lists are only put
 * where a card can find itself.
 */
export interface Matching {
  bySession: Map<string, CalendarMatch>
  byActivity: Map<string, CalendarMatch>
  missed: Set<string>
  unplanned: Set<string>
}

export function matchingOf(calendar: Calendar): Matching {
  return {
    bySession: new Map(calendar.matches.map((one) => [one.session_id, one])),
    byActivity: new Map(calendar.matches.map((one) => [one.activity_id, one])),
    missed: new Set(calendar.missed),
    unplanned: new Set(calendar.unplanned),
  }
}
