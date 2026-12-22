import { useQuery, type QueryClient } from '@tanstack/react-query'
import { deleteJson, getJson, putJson } from './http'
import { powerCurveCheckKey } from './stats'
import { syncStatusKey } from './sync'
import { thresholdsAtIntervalsKey } from './thresholds'
import type { IntervalsConnection } from './types'
import { whenAwake } from './wake'

/**
 * The account's connection to Intervals.icu: whether it has an API key, and
 * saving or removing one of its own (spec 5.6). No answer holds the key.
 */

export const connectionKey = ['intervals', 'connection'] as const

export function useConnection() {
  return useQuery({
    queryKey: connectionKey,
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<IntervalsConnection>('/api/v1/intervals/connection'),
        signal,
      ),
  })
}

/**
 * Save the account's own API key. Answers with the connection as it then
 * stands.
 *
 * The same key twice changes nothing, so this is safe to send again, and a
 * sleeping server is waited for like for a read (spec 5.4).
 *
 * The key goes into the body of this request and nowhere else. Do not call
 * this through `useMutation`: its cache keeps what a mutation was called with.
 */
export function saveKey(apiKey: string): Promise<IntervalsConnection> {
  return whenAwake(() =>
    putJson<IntervalsConnection>('/api/v1/intervals/key', { api_key: apiKey }),
  )
}

/**
 * Remove the account's own API key. Answers with the connection as it then
 * stands. Removing when none is stored is the same answer, so this is safe to
 * send twice too.
 */
export function removeKey(): Promise<IntervalsConnection> {
  return whenAwake(() =>
    deleteJson<IntervalsConnection>('/api/v1/intervals/key'),
  )
}

/**
 * After a key was saved or removed: have asked for again what follows from
 * having one. That is the state of the sync, whose `configured` says so, and
 * the two answers for which the server asks Intervals.icu with the key.
 * Nothing that is stored changes with a key.
 */
export function askAgainAfterKey(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: syncStatusKey })
  void client.invalidateQueries({ queryKey: thresholdsAtIntervalsKey })
  void client.invalidateQueries({ queryKey: powerCurveCheckKey })
}

/**
 * After a save or a removal that did not answer well. It may have gone
 * through all the same, when only its answer was lost: the stored state says.
 */
export function askConnectionAgain(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: connectionKey })
  void client.invalidateQueries({ queryKey: syncStatusKey })
}
