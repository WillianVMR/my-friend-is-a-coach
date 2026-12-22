import { useQueryClient } from '@tanstack/react-query'
import {
  Fragment,
  useCallback,
  useLayoutEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { rememberLanguage, startingLanguage } from './choice'
import {
  currentLanguage,
  DOCUMENT_LANGUAGES,
  setCurrentLanguage,
  type Language,
} from './language'
import { isOffered } from './offered'
import { LanguageContext } from './useLanguage'

/**
 * The language of everything inside, the login page included.
 *
 * It stands inside the application's query client and the router, and around
 * all that shows a word. When the language changes, everything inside is
 * mounted again and what was read from the API is dropped, because the server
 * worded it in the old language: the application's client is emptied here, and
 * the client of the login goes with its `AccountSession`. The address stays.
 */
export function LanguageProvider({ children }: { children: ReactNode }) {
  const application = useQueryClient()
  const [language, setLanguage] = useState(() => {
    const first = startingLanguage()
    // Before anything inside is rendered, which formats as it renders.
    setCurrentLanguage(first)
    return first
  })

  useLayoutEffect(() => {
    document.documentElement.lang = DOCUMENT_LANGUAGES[language]
  }, [language])

  const apply = useCallback(
    (chosen: Language) => {
      if (!isOffered(chosen)) return
      rememberLanguage(chosen)
      if (chosen === currentLanguage()) return
      setCurrentLanguage(chosen)
      application.clear()
      setLanguage(chosen)
    },
    [application],
  )
  const inUse = useMemo(() => ({ language, apply }), [language, apply])

  return (
    <LanguageContext.Provider value={inUse}>
      <Fragment key={language}>{children}</Fragment>
    </LanguageContext.Provider>
  )
}
