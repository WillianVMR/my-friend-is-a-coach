import { useQuery } from '@tanstack/react-query'
import { ApiError, request } from './http'

export const sessionQueryKey = ['session'] as const

/** True when the browser holds a valid session cookie. */
async function fetchSession(): Promise<boolean> {
  try {
    await request('GET', '/api/v1/auth/me')
    return true
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      return false
    }
    throw error
  }
}

export function useSession() {
  return useQuery({
    queryKey: sessionQueryKey,
    queryFn: fetchSession,
    retry: false,
    staleTime: Infinity,
  })
}

export async function login(password: string): Promise<void> {
  await request('POST', '/api/v1/auth/login', { password })
}

export async function logout(): Promise<void> {
  await request('POST', '/api/v1/auth/logout')
}
