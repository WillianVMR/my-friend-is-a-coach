import { useQuery, type QueryClient } from '@tanstack/react-query'
import { getJson, postJson } from './http'
import { thresholdProposalsKey, thresholdsKey } from './thresholds'
import type { StreamsBatch, SyncRun, SyncStatus } from './types'
import { whenAwake } from './wake'

/** Bringing data in from Intervals.icu, and how that went (spec 7.2 and 16). */

export const syncStatusKey = ['sync', 'status'] as const

const fetchStatus = (signal?: AbortSignal) =>
  whenAwake(() => getJson<SyncStatus>('/api/v1/sync/status'), signal)

export function useSyncStatus() {
  return useQuery({
    queryKey: syncStatusKey,
    queryFn: ({ signal }) => fetchStatus(signal),
  })
}

/** How many activities still wait for their streams, and for their numbers. */
export interface Waiting {
  streams: number
  numbers: number
}

/** A sync got through, and what was left to fetch afterwards did not. */
export class LeftUnfinished extends Error {
  readonly reason: unknown

  constructor(reason: unknown) {
    super('The sync went through, but what was left could not be finished')
    this.name = 'LeftUnfinished'
    this.reason = reason
  }
}

// A batch is at most 50 activities, so this is far more than a history holds.
const MOST_BATCHES = 40

/**
 * Sync now: the days since the last sync, and then whatever still waits.
 *
 * One sync fetches the streams of what it brought in and works out their
 * numbers, a batch of each. If more is waiting after it, the batch route is
 * repeated, as `fetchWhatWaits` says.
 *
 * The sync is safe to send twice: the same data writes nothing. So a
 * sleeping server is waited for and asked again, like a read (spec 5.4).
 *
 * Says what is left through `onWaiting`, and answers with what is left at the
 * end: nothing, when everything went through.
 */
export async function syncNow(
  client: QueryClient,
  onWaiting: (waiting: Waiting) => void,
  signal: AbortSignal,
): Promise<Waiting> {
  await whenAwake(() => postJson<SyncRun>('/api/v1/sync/run'), signal)
  return fetchWhatWaits(client, onWaiting, signal)
}

/**
 * Fetch what still waits after a sync: the batch route is repeated until
 * nothing waits, or until a batch moves nothing, which happens when
 * Intervals.icu keeps refusing the streams of an activity.
 *
 * A batch is safe to send twice, so a sleeping server is waited for. Any
 * failure here is a `LeftUnfinished`: what came before it went through.
 */
async function fetchWhatWaits(
  client: QueryClient,
  onWaiting: (waiting: Waiting) => void,
  signal: AbortSignal,
): Promise<Waiting> {
  try {
    // What the state says, not what the run answered: the run may not have
    // been able to fetch streams at all, and then says nothing about them.
    const status = await client.fetchQuery({
      queryKey: syncStatusKey,
      queryFn: () => fetchStatus(signal),
      staleTime: 0,
    })
    let waiting = {
      streams: status.streams_pending,
      numbers: status.model_pending,
    }
    for (let batches = 0; batches < MOST_BATCHES; batches += 1) {
      if ((waiting.streams === 0 && waiting.numbers === 0) || signal.aborted) {
        break
      }
      onWaiting(waiting)
      const batch = await whenAwake(
        () => postJson<StreamsBatch>('/api/v1/sync/streams'),
        signal,
      )
      const next = {
        streams: batch.pending,
        // No word on the numbers means another batch was working them out.
        numbers: batch.model?.pending ?? waiting.numbers,
      }
      const moved =
        next.streams < waiting.streams || next.numbers < waiting.numbers
      waiting = next
      if (!moved) break
    }
    return waiting
  } catch (error) {
    throw new LeftUnfinished(error)
  }
}

/**
 * Have every screen ask again for what a sync may have changed.
 *
 * The state of the connection, every number the Statistics screen shows,
 * every activity on the Calendar and the page of any one of them. So may the
 * thresholds, which have an athlete only once something has come in, and what
 * the rides show, which new rides and their numbers change. Not what
 * Intervals.icu holds: a sync does not change it, and asking calls
 * Intervals.icu.
 */
export function askAgainAfterSync(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: syncStatusKey })
  void client.invalidateQueries({ queryKey: ['stats'] })
  void client.invalidateQueries({ queryKey: ['calendar'] })
  void client.invalidateQueries({ queryKey: ['activities'] })
  void client.invalidateQueries({ queryKey: thresholdsKey })
  void client.invalidateQueries({ queryKey: thresholdProposalsKey })
}
