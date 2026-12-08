import { useQueryClient } from '@tanstack/react-query'
import { useId, useRef, useState } from 'react'
import { explain } from '../../api/explain'
import {
  askAgainAfterPublish,
  runPublish,
  usePublishStatus,
  type PublishRun,
  type PublishStatus,
} from '../../api/publish'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { countOf, formatDateTime, formatDay } from '../../format'
import styles from './planning.module.css'

type State =
  | { phase: 'idle' }
  | { phase: 'sending' }
  | { phase: 'done'; run: PublishRun }
  | { phase: 'failed'; error: unknown }

/**
 * Publish (spec 14.2, decided by the athlete on 2026-12-04, step 13 of stage
 * 2): what a publish would send to the athlete's Intervals.icu calendar, what
 * it would leave and remove, and the button that does it.
 *
 * Every count, day and verdict is the server's: whether anything is pending,
 * whether writes are on, and the sentence of sessions that cannot be sent.
 * What a publish did is said in a status region; a refusal or a failure is
 * `explain`'s sentence in an alert, and stays until the next attempt. Once a
 * publish has answered, or failed, the focus goes to the block's heading: the
 * button may be gone by then.
 */
export function PublishBlock() {
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const client = useQueryClient()
  const asked = usePublishStatus()
  const [state, setState] = useState<State>({ phase: 'idle' })

  async function publish() {
    setState({ phase: 'sending' })
    try {
      const run = await runPublish()
      setState({ phase: 'done', run })
      askAgainAfterPublish(client)
    } catch (error) {
      setState({ phase: 'failed', error })
      // After any failure too, unlike a failed Generate: a failed publish may
      // have removed or sent part of its work, so the status and the planned
      // sessions are asked again and say what is stored now.
      askAgainAfterPublish(client)
    }
    heading.current?.focus()
  }

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        Publish
      </h2>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : (
        <Status
          status={asked.data}
          sending={state.phase === 'sending'}
          onPublish={() => void publish()}
        />
      )}
      {/* There before anything is said in it, so that a screen reader hears it. */}
      <p role="status" className={styles.done}>
        {state.phase === 'done' && ranInWords(state.run)}
      </p>
      {state.phase === 'failed' && (
        <p role="alert" className={styles.failure}>
          {explain(state.error)}
        </p>
      )}
    </section>
  )
}

function Status({
  status,
  sending,
  onPublish,
}: {
  status: PublishStatus
  sending: boolean
  onPublish: () => void
}) {
  // A ruling of step 13: a count of 0 is left out for what changed and for
  // what to remove, which are there only now and then; what to send and what
  // was sent are always said.
  const figures = [
    { name: 'To send', value: status.to_create, shown: true },
    {
      name: 'Changed, to send again',
      value: status.to_update,
      shown: status.to_update > 0,
    },
    { name: 'Already sent', value: status.unchanged, shown: true },
    {
      name: 'Events to remove',
      value: status.to_remove,
      shown: status.to_remove > 0,
    },
  ].filter((one) => one.shown)

  return (
    <>
      {status.first_day !== null && status.last_day !== null && (
        <p className={styles.says}>
          Publish sends the sessions from {formatDay(status.first_day)} to{' '}
          {formatDay(status.last_day)} to your Intervals.icu calendar.
        </p>
      )}
      <div role="group" aria-label="What Publish would do">
        <dl className={styles.figures}>
          {figures.map(({ name, value }) => (
            <div key={name} className={styles.figure}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
      {/*
       * A ruling approved with the plan (step 12 of stage 3): a skipped or a
       * deleted session's event is removed too, and the sentence says so.
       */}
      {status.to_remove > 0 && (
        <p className={styles.says}>
          The events to remove are those of a week that was generated again, and
          of sessions skipped or deleted.
        </p>
      )}
      {status.cannot_sentence !== null && (
        <p className={`${styles.warning} ${styles.cannot}`}>
          {status.cannot_sentence}
        </p>
      )}
      {status.last_published_at !== null && (
        <p className={styles.says}>
          Last published on {formatDateTime(status.last_published_at)}.
        </p>
      )}
      {/*
       * A ruling of step 13: where writes are off, that is the one reason
       * given, whatever is pending; that there is nothing to send would only
       * matter once they are on.
       */}
      {!status.writes_allowed ? (
        <p className={styles.says}>Publishing is turned off on this service.</p>
      ) : !status.pending ? (
        <p className={styles.says}>There is nothing to send.</p>
      ) : (
        <button
          type="button"
          className={`button ${styles.generate}`}
          disabled={sending}
          onClick={onPublish}
        >
          {sending ? 'Publishing…' : 'Publish'}
        </button>
      )}
    </>
  )
}

/** What a publish did, from its own counts. */
function ranInWords(run: PublishRun): string {
  return (
    `Published: ${countOf(run.created, 'session', 'sessions')} sent, ` +
    `${run.updated} changed and sent again, ` +
    `${countOf(run.removed, 'event', 'events')} removed.`
  )
}
