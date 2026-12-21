import { type QueryClient, useQuery } from '@tanstack/react-query'
import { getJson, postJson } from './http'
import type {
  DriftAnswer,
  PublishChecked,
  PublishRun,
  PublishStatus,
  SessionOutside,
} from './types'
import { whenAwake } from './wake'

/**
 * Publishing the plan to the athlete's Intervals.icu calendar (spec 14.2 and
 * 16): what a publish would do now, and the publish itself. Every count and
 * verdict is the server's; nothing is worked out here (decisions D1 and D2).
 */

export type {
  DriftAnswer,
  OutsideSession,
  PublishChecked,
  PublishRun,
  PublishStatus,
  RaceLegAction,
  RaceLegToPublish,
  SessionOutside,
} from './types'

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
 * again what it may have changed. What a publish would do now, every planned
 * session, whose page says whether it is published and when, and, since step
 * 21 of stage 3, every generated week and the Calendar, which carry the mark
 * "Edited outside" that the check after the publish may set or drop.
 *
 * A publish that answered has sent its work. One that failed may have done
 * part of it: the removals are stored before the upsert, an answer that lacks
 * an event stores the others and then fails, and a request cut after the
 * upsert landed leaves the outcome unknown. A refusal may say that writes are
 * off or that another publish ran. Only the stored state says what is true.
 */
export function askAgainAfterPublish(client: QueryClient): void {
  // A publish runs the check for outside edits after its writes, and sending
  // an overwritten session drops its mark: the marks are asked again too.
  void askAgainAfterOutside(client)
}

/**
 * Check for outside edits now (spec 14.4, step 21 of stage 3): the server
 * reads the events of its window in Intervals.icu, marks the sessions whose
 * event is not as it was sent, or is missing, and answers how many it looked
 * at and found.
 *
 * Safe to send twice: it only reads the calendar and writes nothing there, and
 * what it stores is what it found, only where that differs, so a second check
 * stores nothing more. So a sleeping server is waited for and asked again,
 * like a read (spec 5.4).
 */
export function checkOutside(): Promise<PublishChecked> {
  return whenAwake(() => postJson<PublishChecked>('/api/v1/publish/check'))
}

/**
 * The athlete's answer to a session edited outside: `acknowledged` keeps the
 * mark and stops the warning, `overwrite` sends our version at the next
 * publish. The server answers what is now stored of the session.
 *
 * Safe to send twice: the same answer twice writes nothing the second time,
 * and nothing is sent to Intervals.icu until a publish. So a sleeping server
 * is waited for and asked again, like a read (spec 5.4).
 */
export function answerOutside(
  id: string,
  answer: DriftAnswer,
): Promise<SessionOutside> {
  return whenAwake(() =>
    postJson<SessionOutside>(
      `/api/v1/publish/outside/${encodeURIComponent(id)}`,
      { answer },
    ),
  )
}

/**
 * After a check for outside edits or an answer to one, answered or failed in
 * any way, since a failed one may have landed: have asked for again what
 * shows the mark or the list. What a publish would do (its list of sessions
 * edited outside, and an overwrite to send), every generated week on
 * Planning, every planned session's page and the Calendar. A publish asks the
 * same, since it runs the check after its writes. Settles once what is on the
 * page has been read again.
 */
export async function askAgainAfterOutside(client: QueryClient): Promise<void> {
  await Promise.all([
    client.invalidateQueries({ queryKey: publishStatusKey }),
    client.invalidateQueries({ queryKey: ['plan', 'weeks'] }),
    client.invalidateQueries({ queryKey: ['plan', 'session'] }),
    client.invalidateQueries({ queryKey: ['calendar'] }),
  ])
}

/**
 * Have what a publish would do asked for again, and nothing else: after a
 * Generate, whose week changes what a publish would send or remove.
 */
export function askPublishStatusAgain(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: publishStatusKey })
}
