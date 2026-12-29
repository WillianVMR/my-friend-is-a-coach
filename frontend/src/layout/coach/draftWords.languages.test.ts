import { describe, expect, it } from 'vitest'
import { sharedCalendarWords } from '../../pages/calendar/sharedCalendarWords'
import { speaking } from '../../test/language'
import { serverSays } from '../../test/serverWords'
import { wordsNow } from '../../words/catalog'
import { LANGUAGES } from '../../words/language'
import { draftStandingWords } from './draftWords'

/**
 * The sentences the cards compare with the server's, held to its catalog in
 * every language. A refusal comes without its last stop and `explain` puts it
 * back, as here, so the card compares the sentence with it.
 */
describe.each(LANGUAGES)(
  'what a card compares with the server in %s',
  (language) => {
    it('is the very sentence of a newer draft', () => {
      speaking(language)
      expect(wordsNow(draftStandingWords).replaced).toBe(
        `${serverSays('A newer draft replaced this one', language)}.`,
      )
    })

    it('begins the sentence of a week changed since the draft, which says more', () => {
      speaking(language)
      const said = `${serverSays(
        'The week changed since this draft. Ask the coach for a new one',
        language,
      )}.`
      const { weekChanged } = wordsNow(draftStandingWords)
      expect(said.startsWith(`${weekChanged} `)).toBe(true)
    })

    it('is the server’s name for a workout with none, on a chip', () => {
      speaking(language)
      expect(wordsNow(sharedCalendarWords).untitled).toBe(
        serverSays('Untitled', language),
      )
    })
  },
)
