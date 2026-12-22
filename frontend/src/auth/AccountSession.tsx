import { QueryClientProvider, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState, type ReactNode } from 'react'
import { logout, sessionQueryKey } from '../api/auth'
import { accountLanguageKey, saveAccountLanguage } from '../api/language'
import { createQueryClient } from '../api/queryClient'
import type { SessionStatus } from '../api/types'
import { offersAChoice } from '../words/offered'
import { useLanguage } from '../words/useLanguage'
import { AccountContext, type Account } from './account'
import { AccountLanguageReader } from './AccountLanguageReader'

/**
 * One login, from its start to its end, and everything read during it.
 *
 * What the API answers is kept in a client of this login alone. When the login
 * ends, by Log out or because the server no longer knows the session, this
 * leaves the page and its client goes with it; the next login starts with an
 * empty one. So nothing of one account can be shown to the next, not even the
 * answer to a write that was still on its way: it lands in the client that is
 * gone.
 */
export function AccountSession({
  session,
  children,
}: {
  session: SessionStatus
  children: ReactNode
}) {
  const application = useQueryClient()
  const { apply } = useLanguage()
  const [client] = useState(() =>
    createQueryClient(() => {
      // Back to the login page, unless somebody has logged in since.
      if (application.getQueryData(sessionQueryKey) === session) {
        application.setQueryData(sessionQueryKey, null)
      }
    }),
  )
  const account = useMemo<Account>(
    () => ({
      name: session.name,
      logOut: async () => {
        await logout()
        application.setQueryData(sessionQueryKey, null)
      },
      saveLanguage: async (language) => {
        const saved = await saveAccountLanguage(language)
        // Answered after this login ended: it is not the next one's language.
        if (application.getQueryData(sessionQueryKey) !== session) return
        // A read still on its way may answer what was stored before.
        await client.cancelQueries({ queryKey: accountLanguageKey })
        client.setQueryData(accountLanguageKey, saved)
        if (saved.language !== null) apply(saved.language)
      },
    }),
    [application, apply, client, session],
  )

  return (
    <AccountContext.Provider value={account}>
      <QueryClientProvider client={client}>
        {offersAChoice() && <AccountLanguageReader />}
        {children}
      </QueryClientProvider>
    </AccountContext.Provider>
  )
}
