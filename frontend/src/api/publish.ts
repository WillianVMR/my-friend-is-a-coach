import { type QueryClient, useQuery } from '@tanstack/react-query'
import { getJson, postJson } from './http'
import type { PublishRun, PublishStatus } from './types'
import { whenAwake } from './wake'

/**
 * Publishing the plan to the athlete's Intervals.icu calendar (spec 14.2 and
 * 16): what a publish would do now, and the publish itself. Every count and
 * verdict is the server's; nothing is worked out here (decisions D1 and D2).
 */

export type { PublishRun, PublishStatus } from './types'

/** Where what a publish would do is kept, once read. */
export const publishStatusKey = ['publish', 'status'] as const

/** What a publish would do now, which the server works out from its database alone. */
export function usePublishStatus() {
  return useQuery({
    queryKey: publishStatusKey,
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<PublishStatus>('/api/v1/publish/status'), signal),
  })
}

/**
 * Publish now: the server deletes the events of weeks generated again, then
 * sends what is new or changed in its window, and answers what it did.
 *
 * A publish is safe to send twice: one runs at a time, and what was sent and
 * has not changed is not sent again, so a second one sends nothing. So a
 * sleeping server is waited for and asked again, like a read (spec 5.4).
 */
export function runPublish(): Promise<PublishRun> {
  return whenAwake(() => postJson<PublishRun>('/api/v1/publish/run'))
}

/**
 * After a publish, whether it answered or failed in any way: have asked for
 * again what it may have changed. What a publish would do now, and every
 * planned session, whose page says whether it is published and when.
 *
 * A publish that answered has sent its work. One that failed may have done
 * part of it: the removals are stored before the upsert, an answer that lacks
 * an event stores the others and then fails, and a request cut after the
 * upsert landed leaves the outcome unknown. A refusal may say that writes are
 * off or that another publish ran. Only the stored state says what is true.
 */
export function askAgainAfterPublish(client: QueryClient): void {
  askPublishStatusAgain(client)
  void client.invalidateQueries({ queryKey: ['plan', 'session'] })
}

/**
 * Have what a publish would do asked for again, and nothing else: after a
 * Generate, whose week changes what a publish would send or remove.
 */
export function askPublishStatusAgain(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: publishStatusKey })
}
