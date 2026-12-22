import { vi } from 'vitest'
import { LANGUAGE_STORAGE_KEY } from '../words/choice'
import {
  DEFAULT_LANGUAGE,
  LANGUAGES,
  setCurrentLanguage,
  type Language,
} from '../words/language'
import { offerInATest } from '../words/offered'
import type { Asked } from './backend'

/**
 * The language of a test. Every test is in English, with only English offered,
 * unless it calls one of these; `setup.ts` puts that back.
 */

/** English again, nothing else offered and nothing remembered. For `setup.ts`. */
export function onlyEnglish() {
  offerInATest([DEFAULT_LANGUAGE])
  setCurrentLanguage(DEFAULT_LANGUAGE)
  localStorage.clear()
  sessionStorage.clear()
}

/** Offer all three languages. Call before rendering. */
export function offerEveryLanguage() {
  offerInATest(LANGUAGES)
}

/**
 * Offer all three languages and speak `language`: at once for what is called
 * with nothing rendered, and as the one this browser used last for an
 * application rendered after. That one also asks for its account's language
 * behind the login: see `accountLanguageRoutes`.
 */
export function speaking(language: Language) {
  offerEveryLanguage()
  setCurrentLanguage(language)
  localStorage.setItem(LANGUAGE_STORAGE_KEY, language)
}

/** The browser's own languages, first the one it prefers. Restore the mocks after. */
export function browserSpeaks(...tags: string[]) {
  vi.spyOn(navigator, 'languages', 'get').mockReturnValue(tags)
}

/** The two routes of an account's language, kept as the server keeps it; null when never chosen. */
export function accountLanguageRoutes(language: Language | null = null) {
  let kept = language
  return {
    'GET /api/v1/language': () => Response.json({ language: kept }),
    'PUT /api/v1/language': (asked?: Asked) => {
      const sent = asked?.body as { language: Language }
      kept = sent.language
      return Response.json({ language: kept })
    },
  }
}
