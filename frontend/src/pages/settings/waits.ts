import type { Waiting } from '../../api/sync'
import { wordsNow } from '../../words/catalog'
import { waitsWords } from './waitsWords'

const WHAT = ['streams', 'laps', 'numbers'] as const

/** What still waits, a sentence for each: "12 activities wait for their streams." */
export function whatWaits(
  waiting: Waiting,
): { what: keyof Waiting; sentence: string }[] {
  const words = wordsNow(waitsWords)
  return WHAT.filter((what) => waiting[what] > 0).map((what) => ({
    what,
    sentence: words[what](waiting[what]),
  }))
}
