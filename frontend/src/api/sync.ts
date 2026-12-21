import { useQuery, type QueryClient } from '@tanstack/react-query'
import { profileKey } from './athlete'
import { getJson, postJson } from './http'
import { askPlanAgain } from './plan'
import { thresholdProposalsKey, thresholdsKey } from './thresholds'
import type { Backfill, StreamsBatch, SyncRun, SyncStatus } from './types'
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

/** How many activities still wait for their streams, pool swims for their laps, and activities for their numbers. */
export interface Waiting {
  streams: number
  laps: number
  numbers: number
}

/** A sync or an import got through, and what was left to fetch afterwards did not. */
export class LeftUnfinished extends Error {
  readonly reason: unknown

  constructor(reason: unknown) {
    super('What came in went through, but what was left could not be finished')
    this.name = 'LeftUnfinished'
    this.reason = reason
  }
}

// A batch of streams ends after 50 activities or after 20 seconds, whichever
// comes first, so the count of activities does not bound the number of
// batches. The loop ends when a batch moves nothing; this only guards against
// a server that always claims to have moved something.
const MOST_BATCHES = 100

/** How far back a history import asks. The screen's sentences say this number too. */
export const HISTORY_MONTHS = 24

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
 * Import history: the last `HISTORY_MONTHS` months again, summaries only, and
 * then whatever still waits, as after a sync.
 *
 * The import is safe to send twice: the same history writes nothing. So a
 * sleeping server is waited for and asked again, like the sync.
 *
 * When stored activities are missing from Intervals.icu, the import changes
 * nothing and is refused with what it found (`ApiError.deletions`). Only the
 * person at the screen accepts that they are gone: `acceptGone` is the count
 * they were shown, sent as `confirm_deletions`. That import is safe twice too:
 * the first marks them deleted, and the repeat accepts no more than the same
 * count and finds nothing missing.
 *
 * Says what the import answered through `onImported`, what is left through
 * `onWaiting`, and answers with what is left at the end.
 */
export async function importHistory(
  client: QueryClient,
  onImported: (found: Backfill) => void,
  onWaiting: (waiting: Waiting) => void,
  signal: AbortSignal,
  acceptGone?: number,
): Promise<Waiting> {
  const path =
    acceptGone === undefined
      ? `/api/v1/sync/backfill?months=${HISTORY_MONTHS}`
      : `/api/v1/sync/backfill?months=${HISTORY_MONTHS}&confirm_deletions=${acceptGone}`
  const found = await whenAwake(() => postJson<Backfill>(path), signal)
  onImported(found)
  return fetchWhatWaits(client, onWaiting, signal)
}

/**
 * Fetch what still waits after a sync or an import: the batch route is repeated until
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
      laps: status.laps_pending,
      numbers: status.model_pending,
    }
    for (let batches = 0; batches < MOST_BATCHES; batches += 1) {
      if (
        (waiting.streams === 0 &&
          waiting.laps === 0 &&
          waiting.numbers === 0) ||
        signal.aborted
      ) {
        break
      }
      onWaiting(waiting)
      const batch = await whenAwake(
        () => postJson<StreamsBatch>('/api/v1/sync/streams'),
        signal,
      )
      const next = {
        streams: batch.pending,
        // No word on the laps or the numbers means another batch was working on them.
        laps: batch.laps?.pending ?? waiting.laps,
        numbers: batch.model?.pending ?? waiting.numbers,
      }
      const moved =
        next.streams < waiting.streams ||
        next.laps < waiting.laps ||
        next.numbers < waiting.numbers
      waiting = next
      // What the batch says is waiting is what the stored state now holds:
      // the screen says it at once, without asking for the state again.
      client.setQueryData<SyncStatus>(syncStatusKey, (stored) =>
        stored === undefined
          ? undefined
          : {
              ...stored,
              streams_pending: next.streams,
              laps_pending: next.laps,
              model_pending: next.numbers,
            },
      )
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
 * profile, whose time zone a sync copies from Intervals.icu and which has an
 * athlete only once something has come in (a ruling of step 1 of stage 3); the
 * thresholds, which have an athlete only once something has come in, and what
 * the rides show, which new rides and their numbers change; and the plan,
 * whose list of what is missing names a sync too old and has an athlete only
 * once something has come in. Not what Intervals.icu holds: a sync does not
 * change it, and asking calls Intervals.icu.
 */
export function askAgainAfterSync(client: QueryClient): void {
  askPlanAgain(client)
  void client.invalidateQueries({ queryKey: syncStatusKey })
  void client.invalidateQueries({ queryKey: ['stats'] })
  void client.invalidateQueries({ queryKey: ['calendar'] })
  void client.invalidateQueries({ queryKey: ['activities'] })
  void client.invalidateQueries({ queryKey: profileKey })
  void client.invalidateQueries({ queryKey: thresholdsKey })
  void client.invalidateQueries({ queryKey: thresholdProposalsKey })
}
