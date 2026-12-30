import { useEffect, useSyncExternalStore } from 'react'
import { request } from './http'

/**
 * Whether a newer version of the application is out (spec 4).
 *
 * A tab left open keeps running the script it was loaded with, whatever was
 * deployed since. The build names its entry script by its content, and the
 * page at `/` names the one of the version that is served now, so another name
 * there is another version. The server has nothing to add to that.
 *
 * The free host sleeps when nobody asks it anything, and any request wakes it
 * (spec 5.4). So this one goes out only when somebody comes back to the tab,
 * never on a timer. It does not go through `whenAwake`: nobody waits for it,
 * and when it fails there is nothing to say.
 */

/** The least time between two looks. */
export const ASK_AGAIN_AFTER_MS = 10 * 60_000

/** The entry script as the build names it. The development server, the mock and the tests have none. */
const ENTRY_SCRIPT = /^\/assets\/index-[\w-]+\.js$/

/** The browser's own reload, apart so that a test can hold that it was asked for. */
export const page = { reload: () => window.location.reload() }

let askedAt: number | null = null
let seen = seenInTheAddress()
const listeners = new Set<() => void>()

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

/** Look whenever somebody comes back to this tab, and say whether a newer version was seen. */
export function useNewVersion(): boolean {
  useEffect(() => {
    const look = () => void lookForANewVersion()
    document.addEventListener('visibilitychange', look)
    // A window beside another one is never out of view: it only loses the focus.
    window.addEventListener('focus', look)
    return () => {
      document.removeEventListener('visibilitychange', look)
      window.removeEventListener('focus', look)
    }
  }, [])
  return useSyncExternalStore(subscribe, () => seen)
}

async function lookForANewVersion(): Promise<void> {
  if (seen || document.visibilityState !== 'visible') return
  const ours = entryScriptOf(document)
  if (ours === null) return
  const now = Date.now()
  if (askedAt !== null && now - askedAt < ASK_AGAIN_AFTER_MS) return
  askedAt = now
  const served = await servedEntryScript()
  if (served === null || served === ours) return
  seen = true
  for (const listener of listeners) listener()
}

/** The entry script `/` names now; null when it could not be read, or is not the application's page. */
async function servedEntryScript(): Promise<string | null> {
  try {
    const response = await request('GET', '/', undefined, undefined, 'no-cache')
    const html = await response.text()
    return entryScriptOf(new DOMParser().parseFromString(html, 'text/html'))
  } catch {
    return null
  }
}

function entryScriptOf(from: Document): string | null {
  for (const script of from.querySelectorAll('script[type="module"]')) {
    const src = script.getAttribute('src')
    if (src !== null && ENTRY_SCRIPT.test(src)) return src
  }
  return null
}

/** In the mock alone, `?version=new` in the address shows the notice. */
function seenInTheAddress(): boolean {
  if (import.meta.env.MODE !== 'mock') return false
  return new URLSearchParams(window.location.search).get('version') === 'new'
}

/** For the tests alone (`src/test/setup.ts`): nothing asked and nothing seen. */
export function forgetTheVersionInATest(): void {
  askedAt = null
  seen = false
}
