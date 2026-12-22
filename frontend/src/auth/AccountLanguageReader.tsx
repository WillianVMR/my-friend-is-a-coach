import { useEffect } from 'react'
import { useAccountLanguage } from '../api/language'
import { useLanguage } from '../words/useLanguage'

/**
 * Speak the language of the account that logged in, once it is read. An
 * account that never chose one leaves the language as it is, and so does a
 * read that fails. Shows nothing. Only where there is a language to choose.
 */
export function AccountLanguageReader() {
  const { apply } = useLanguage()
  const chosen = useAccountLanguage().data?.language ?? null

  useEffect(() => {
    if (chosen !== null) apply(chosen)
  }, [chosen, apply])

  return null
}
