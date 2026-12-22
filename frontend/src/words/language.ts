/**
 * The languages of the application, and the one it speaks now.
 *
 * What is kept here is what code outside a component needs: a formatter and
 * the header of a request read `currentLanguage()`. Only `LanguageProvider`
 * sets it, and it mounts the whole tree again when it does, so nothing has to
 * watch it for a change.
 */

export const LANGUAGES = ['en', 'pt', 'es'] as const

/** The code of a language, as the API writes it. */
export type Language = (typeof LANGUAGES)[number]

/** What the application speaks where nothing else is known. */
export const DEFAULT_LANGUAGE: Language = 'en'

/** The locale the browser's own `Intl` writes each language's dates and numbers in. */
export const LOCALES: Readonly<Record<Language, string>> = {
  en: 'en-GB',
  pt: 'pt-BR',
  es: 'es',
}

/** What the page says its language is, in the `lang` of its document. */
export const DOCUMENT_LANGUAGES: Readonly<Record<Language, string>> = {
  en: 'en',
  pt: 'pt-BR',
  es: 'es',
}

export function isLanguage(value: unknown): value is Language {
  return LANGUAGES.some((language) => language === value)
}

let current: Language = DEFAULT_LANGUAGE

/** The language the application speaks now. A component asks `useLanguage` or `useWords`. */
export function currentLanguage(): Language {
  return current
}

/** For `LanguageProvider`, and for the tests (`src/test/language.ts`). */
export function setCurrentLanguage(language: Language): void {
  current = language
}
