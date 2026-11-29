import { vi } from 'vitest'

type Handler = () => Response | Promise<Response>

export interface RecordedCall {
  method: string
  path: string
  body: unknown
}

/**
 * Replace `fetch` with a fake backend for one test.
 *
 * `routes` maps "METHOD /path" to a handler. A request to any other route
 * fails the test, so the frontend cannot quietly call something unexpected.
 */
export function stubBackend(routes: Record<string, Handler>): RecordedCall[] {
  const calls: RecordedCall[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      const path = String(input)
      calls.push({
        method,
        path,
        body: init?.body ? JSON.parse(String(init.body)) : undefined,
      })
      const handler = routes[`${method} ${path}`]
      if (!handler) {
        throw new Error(`Unexpected request: ${method} ${path}`)
      }
      return handler()
    }),
  )
  return calls
}

export const loggedIn: Handler = () =>
  Response.json({ authenticated: true }, { status: 200 })

export const loggedOut: Handler = () =>
  Response.json({ detail: 'Not logged in' }, { status: 401 })

export const noContent: Handler = () => new Response(null, { status: 204 })
