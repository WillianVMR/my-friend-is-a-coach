import { createContext, useContext } from 'react'
import type { Catalog, WordsOf } from './catalog'
import { currentLanguage, type Language } from './language'

export interface LanguageInUse {
  language: Language
  /**
   * Speak `language` from now on, and remember it in this browser. The tree is
   * mounted again. A language that is not offered is left alone.
   */
  apply: (language: Language) => void
}

export const LanguageContext = createContext<LanguageInUse | null>(null)

/** Outside a provider the language is what it is, and nothing changes it. */
const fixed = (): LanguageInUse => ({
  language: currentLanguage(),
  apply: () => {},
})

export function useLanguage(): LanguageInUse {
  return useContext(LanguageContext) ?? fixed()
}

/** The words of `from` in the current language. */
export function useWords<English>(from: Catalog<English>): WordsOf<English> {
  return from[useLanguage().language]
}
