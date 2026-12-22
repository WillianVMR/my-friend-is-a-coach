import { useQuery } from '@tanstack/react-query'
import type { Language } from '../words/language'
import { getJson, putJson } from './http'
import type { AccountLanguage } from './types'
import { whenAwake } from './wake'

/** The language an account chose, kept on the server so that it follows the athlete. */

export const accountLanguageKey = ['language'] as const

/** Read once for each login: the screen does not change its language by itself later. */
export function useAccountLanguage() {
  return useQuery({
    queryKey: accountLanguageKey,
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<AccountLanguage>('/api/v1/language'), signal),
    staleTime: Infinity,
  })
}

/**
 * Store the account's language. The same one twice changes nothing, so this
 * waits for a sleeping server like a read (spec 5.4). A screen calls
 * `useAccount().saveLanguage`, which also applies it.
 */
export function saveAccountLanguage(
  language: Language,
): Promise<AccountLanguage> {
  return whenAwake(() =>
    putJson<AccountLanguage>('/api/v1/language', { language }),
  )
}
