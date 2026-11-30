import { useSyncExternalStore } from 'react'
import { ApiError, getJson, NetworkError } from './http'

/**
 * A server that sleeps (spec 5.4).
 *
 * The free host stops the service after 15 minutes without a request and takes
 * about a minute to start it again. A page that was left open then asks a
 * service that is not there. `whenAwake` wraps such a request: if no answer
 * comes from the application, it asks `/health` until the service is up and
 * then asks once more. `/health` is what tells "not up yet" from "up and
 * failing" (spec 16): it answers as soon as the service runs, whatever state
 * the rest is in.
 */

/** How long things take. Tests make them shorter. */
export const timing = {
  /** An answer slower than this gets an explanation: the server may be waking up. */
  slowMs: 4_000,
  /** How often to ask the health check while the server is not up. */
  pollMs: 3_000,
  /** When to stop asking. Waking takes about a minute. */
  giveUpMs: 120_000,
}

// How many requests are waiting for the server to wake up, and who wants to know.
let waiting = 0
const listeners = new Set<() => void>()

function change(by: number) {
  waiting += by
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

/** True while some request is waiting for the server to wake up. */
export function useWaking(): boolean {
  return useSyncExternalStore(subscribe, () => waiting > 0)
}

/**
 * Make `call`, and if the server turns out to be asleep, wait for it and call again.
 *
 * `signal` stops the waiting when nobody needs the answer any more.
 */
export async function whenAwake<T>(
  call: () => Promise<T>,
  signal?: AbortSignal,
): Promise<T> {
  let explained = false
  const explain = () => {
    if (!explained) {
      explained = true
      change(+1)
    }
  }
  // The host may also hold a request until the service is up. That looks like
  // a slow answer, not an error.
  const slow = setTimeout(explain, timing.slowMs)
  try {
    try {
      return await call()
    } catch (error) {
      if (answeredByTheApplication(error)) throw error
      // An error status while the health check answers: up and failing, not asleep.
      if (error instanceof ApiError && (await isAwake())) throw error
      explain()
      await untilAwake(signal)
      return await call()
    }
  } finally {
    clearTimeout(slow)
    if (explained) change(-1)
  }
}

/** Refusals such as "not logged in" are answers. Server errors may be the host's. */
function answeredByTheApplication(error: unknown): boolean {
  return error instanceof ApiError && error.status < 500
}

async function isAwake(): Promise<boolean> {
  try {
    const health = await getJson<{ status?: unknown }>('/health')
    return health.status === 'ok'
  } catch {
    return false
  }
}

async function untilAwake(signal?: AbortSignal): Promise<void> {
  const started = Date.now()
  while (!(await isAwake())) {
    if (signal?.aborted || Date.now() - started >= timing.giveUpMs) {
      throw new NetworkError()
    }
    await new Promise((resolve) => setTimeout(resolve, timing.pollMs))
  }
}
