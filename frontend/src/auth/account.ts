import { createContext, useContext } from 'react'

/** The account that is logged in, and how to leave it. */
export interface Account {
  name: string
  logOut: () => Promise<void>
}

export const AccountContext = createContext<Account | null>(null)

/** Who is logged in. Only for what is shown behind the login. */
export function useAccount(): Account {
  const account = useContext(AccountContext)
  if (account === null) throw new Error('Nobody is logged in here')
  return account
}
