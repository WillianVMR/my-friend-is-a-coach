import { useQuery } from '@tanstack/react-query'
import { ApiError, getJson, request } from './http'
import type { SessionStatus } from './types'

export const sessionQueryKey = ['session'] as const

/** Who is logged in; null when the browser holds no valid session cookie. */
export async function fetchSession(): Promise<SessionStatus | null> {
  try {
    return await getJson<SessionStatus>('/api/v1/auth/me')
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      return null
    }
    throw error
  }
}

/**
 * Who is logged in, kept in the client around the whole application. Behind
 * the login another client is in reach (`AccountSession`): ask `useAccount`
 * there.
 */
export function useSession() {
  return useQuery({
    queryKey: sessionQueryKey,
    queryFn: fetchSession,
    retry: false,
    staleTime: Infinity,
  })
}

/** Log in to the account called `name`, or to the owner's when it is empty. */
export async function login(name: string, password: string): Promise<void> {
  await request(
    'POST',
    '/api/v1/auth/login',
    name === '' ? { password } : { name, password },
  )
}

export async function logout(): Promise<void> {
  await request('POST', '/api/v1/auth/logout')
}
