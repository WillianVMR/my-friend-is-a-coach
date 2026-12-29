import type { MarkedSessions } from '../../api/stats'
import { wordsNow } from '../../words/catalog'
import { weeksWords } from './weeksWords'

/** How many sessions of a bar are marked hot and at altitude, in one line; null with none. */
export function markedLine({
  hot,
  at_altitude: high,
}: MarkedSessions): string | null {
  const words = wordsNow(weeksWords)
  if (hot > 0 && high > 0) return words.markedBoth(hot, high)
  if (hot > 0) return words.markedHot(hot)
  return high > 0 ? words.markedAtAltitude(high) : null
}
