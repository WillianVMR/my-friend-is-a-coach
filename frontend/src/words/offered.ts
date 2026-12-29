import { LANGUAGES, type Language } from './language'

/**
 * Which languages the application offers. This is the one place that says.
 *
 * All three, everywhere. A test is the exception: `src/test/setup.ts` offers
 * English alone, unless the test asks for the others. While only one language
 * is offered nothing else of `src/words` does anything: the browser is not
 * asked for its languages, its storage is not touched, and no request is made
 * about a language.
 */

let offeredByATest: readonly Language[] | null = null

export function offeredLanguages(): readonly Language[] {
  return offeredByATest ?? LANGUAGES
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
