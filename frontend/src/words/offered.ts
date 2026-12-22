import { DEFAULT_LANGUAGE, LANGUAGES, type Language } from './language'

/**
 * Which languages the application offers. This is the one place that says.
 *
 * Only English, until every screen has its words in the other two; the mock
 * (`pnpm dev:mock`) offers all three, so they can be looked at. While only
 * English is offered nothing else of `src/words` does anything: the browser is
 * not asked for its languages, its storage is not touched, and no request is
 * made about a language.
 */

const ONLY_ENGLISH: readonly Language[] = [DEFAULT_LANGUAGE]

let offeredByATest: readonly Language[] | null = null

export function offeredLanguages(): readonly Language[] {
  if (offeredByATest !== null) return offeredByATest
  return import.meta.env.MODE === 'mock' ? LANGUAGES : ONLY_ENGLISH
}

export function isOffered(language: Language): boolean {
  return offeredLanguages().includes(language)
}

/** Whether there is a language to choose at all. */
export function offersAChoice(): boolean {
  return offeredLanguages().length > 1
}

/** For the tests alone (`src/test/language.ts`): what is offered, or null for the rule above. */
export function offerInATest(languages: readonly Language[] | null): void {
  offeredByATest = languages
}
