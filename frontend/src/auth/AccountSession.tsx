import { QueryClientProvider, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState, type ReactNode } from 'react'
import { logout, sessionQueryKey } from '../api/auth'
import { createQueryClient } from '../api/queryClient'
import type { SessionStatus } from '../api/types'
import { AccountContext, type Account } from './account'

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
    }),
    [application, session.name],
  )

  return (
    <AccountContext.Provider value={account}>
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    </AccountContext.Provider>
  )
}
