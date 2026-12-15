import type { Calendar, CalendarMatch, MatchKind } from '../../api/types'
import { formatShare } from '../../format'

/**
 * What a planned session and the activity that carried it out are called on
 * screen (spec 13.1, stage 4 step 2). The class of a pair is the server's
 * verdict; these are only its words, one fixed word per class, and every
 * screen says them from here.
 */
export const MATCH_WORDS: Record<MatchKind | 'none', string> = {
  done_as_planned: 'Done as planned',
  partial: 'Partial',
  exceeded: 'Exceeded',
  // A pair with no ratio to judge by: done, and no more is said.
  none: 'Done',
}

/** A planned session no activity carried out, as the server says. */
export const MISSED = 'Missed'

/** An activity of no planned session, as the server says. */
export const UNPLANNED = 'Unplanned'

/** The words of a pair's class; null is a pair with no ratio. */
export function matchWords(kind: MatchKind | null): string {
  return MATCH_WORDS[kind ?? 'none']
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
