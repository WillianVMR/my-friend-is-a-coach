import { DEFAULT_LANGUAGE, isLanguage, type Language } from './language'
import { isOffered, offersAChoice } from './offered'

/** Where the browser keeps the language it used last. */
export const LANGUAGE_STORAGE_KEY = 'language'

/**
 * The language to start in, before anybody's account was read: the one this
 * browser used last, else the first of the browser's own languages that is
 * offered, else English. The account's language, once read, goes before all of
 * these (`src/auth/AccountLanguageReader.tsx`).
 */
export function startingLanguage(): Language {
  if (!offersAChoice()) return DEFAULT_LANGUAGE
  const named = languageOfTheAddress()
  if (named !== null) {
    rememberLanguage(named)
    return named
  }
  return rememberedLanguage() ?? languageOfTheBrowser() ?? DEFAULT_LANGUAGE
}

/** Keep `language` as the one this browser used last. */
export function rememberLanguage(language: Language): void {
  if (!offersAChoice()) return
  try {
    localStorage.setItem(LANGUAGE_STORAGE_KEY, language)
  } catch {
    // A browser may refuse its storage. The language then lasts as long as the page.
  }
}

function rememberedLanguage(): Language | null {
  try {
    return offered(localStorage.getItem(LANGUAGE_STORAGE_KEY))
  } catch {
    return null
  }
}

/** By the part before the first hyphen, so `pt-PT` is Portuguese. */
function languageOfTheBrowser(): Language | null {
  for (const tag of navigator.languages) {
    const language = offered(tag.split('-')[0]?.toLowerCase())
    if (language !== null) return language
  }
  return null
}

/** In the mock alone, `?language=pt` in the address chooses a language to look at. */
function languageOfTheAddress(): Language | null {
  if (import.meta.env.MODE !== 'mock') return null
  return offered(new URLSearchParams(window.location.search).get('language'))
}

function offered(value: unknown): Language | null {
  return isLanguage(value) && isOffered(value) ? value : null
}
