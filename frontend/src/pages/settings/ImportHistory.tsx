import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { explain } from '../../api/explain'
import { ApiError } from '../../api/http'
import {
  askAgainAfterSync,
  HISTORY_MONTHS,
  importHistory,
  LeftUnfinished,
  type Waiting,
} from '../../api/sync'
import type { Backfill, Deletions } from '../../api/types'
import { countOf } from '../../format'
import { MissingQuestion } from './MissingQuestion'
import styles from './settings.module.css'
import { waits } from './waits'

type State =
  | { phase: 'idle' }
  | { phase: 'importing' }
  | { phase: 'finishing'; waiting: Waiting }
  | { phase: 'done'; everything: boolean }
  | { phase: 'failed'; error: unknown }
  // Refused because stored activities are missing: the question is open.
  | { phase: 'asking'; said: string; deletions: Deletions }
  // The question was answered by leaving them: nothing was sent.
  | { phase: 'left' }

/**
 * The block that imports the history again (spec 7.2), and says how that is
 * going. It stands under Sync now and never moves: only its lines change.
 *
 * `held` is true while a sync runs, and `onBusy` tells the section while an
 * import does, so that only one of the two runs at a time.
 */
export function ImportHistory({
  held,
  onBusy,
}: {
  held: boolean
  onBusy: (busy: boolean) => void
}) {
  const client = useQueryClient()
  const [state, setState] = useState<State>({ phase: 'idle' })
  // What the import answered, until the next one starts.
  const [found, setFound] = useState<Backfill | null>(null)
  // Leaving the screen stops the waiting, not a call that is already on its way.
  const leaving = useRef<AbortController | null>(null)
  useEffect(() => () => leaving.current?.abort(), [])
  // Where the keyboard goes once the question is answered.
  const heading = useRef<HTMLHeadingElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  // Left: the button is enabled again only now, so it takes the keyboard now.
  useEffect(() => {
    if (state.phase === 'left') button.current?.focus()
  }, [state.phase])
  // When a sync starts, what this block last said is no longer what stands.
  // An open question still stands: the sync does not answer it. Done while
  // rendering, as the sync's start is seen here.
  const [heldBefore, setHeldBefore] = useState(held)
  if (held !== heldBefore) {
    setHeldBefore(held)
    if (held) {
      if (state.phase !== 'asking') setState({ phase: 'idle' })
      setFound(null)
    }
  }

  const busy = state.phase === 'importing' || state.phase === 'finishing'
  const asking = state.phase === 'asking'

  /** `acceptGone`: how many missing activities the person accepted as gone. */
  async function start(acceptGone?: number) {
    const controller = new AbortController()
    leaving.current = controller
    setState({ phase: 'importing' })
    setFound(null)
    onBusy(true)
    try {
      const left = await importHistory(
        client,
        (answer) => {
          setFound(answer)
          // The first history brings an athlete, thresholds and a calendar:
          // show them now, while the batches still run.
          askAgainAfterSync(client)
        },
        (waiting) => setState({ phase: 'finishing', waiting }),
        controller.signal,
        acceptGone,
      )
      setState({
        phase: 'done',
        everything: left.streams === 0 && left.laps === 0 && left.numbers === 0,
      })
    } catch (error) {
      setState(
        error instanceof ApiError && error.deletions !== null
          ? {
              phase: 'asking',
              said: explain(error),
              deletions: error.deletions,
            }
          : { phase: 'failed', error },
      )
    } finally {
      onBusy(false)
      // Whatever happened, the state may have changed, and much else with it.
      askAgainAfterSync(client)
    }
  }

  return (
    <div className={styles.block}>
      <h3 ref={heading} tabIndex={-1} className={styles.subheading}>
        History
      </h3>
      <p className={styles.aside}>
        An import asks Intervals.icu about the last {HISTORY_MONTHS} months
        again. It brings in what a sync does not reach, and the same history
        twice changes nothing. It marks nothing as deleted without asking you
        first.
      </p>
      <div className={styles.sync}>
        <button
          ref={button}
          type="button"
          className="button"
          disabled={held || busy || asking}
          onClick={() => void start()}
        >
          {busy ? 'Importing\u2026' : 'Import history'}
        </button>
        {state.phase === 'importing' && (
          <p role="status" className={styles.progress}>
            Asking Intervals.icu for the last {HISTORY_MONTHS} months.
          </p>
        )}
        {state.phase === 'finishing' && (
          <p role="status" className={styles.progress}>
            Fetching what is left.
            {state.waiting.streams > 0 &&
              ` ${waits(state.waiting.streams, 'streams')}`}
            {state.waiting.laps > 0 && ` ${waits(state.waiting.laps, 'laps')}`}
            {state.waiting.numbers > 0 &&
              ` ${waits(state.waiting.numbers, 'numbers')}`}
          </p>
        )}
        {state.phase === 'done' && (
          <p role="status" className={styles.progress}>
            {state.everything
              ? 'Imported.'
              : 'Imported, but not everything could be finished. Sync now carries on.'}
          </p>
        )}
        {state.phase === 'left' && (
          <p role="status" className={styles.progress}>
            Nothing was changed.
          </p>
        )}
        {state.phase === 'failed' && (
          <p role="alert" className={styles.failure}>
            {state.error instanceof LeftUnfinished
              ? `Imported, but what was left could not be finished: ${explain(state.error.reason)} Sync now carries on.`
              : explain(state.error)}
          </p>
        )}
      </div>
      {state.phase === 'asking' && (
        <MissingQuestion
          said={state.said}
          deletions={state.deletions}
          held={held}
          onAccept={(gone) => {
            // The accept button goes, and a disabled button cannot hold the
            // keyboard: the heading of the block takes it.
            heading.current?.focus()
            void start(gone)
          }}
          onLeave={() => setState({ phase: 'left' })}
        />
      )}
      {found && (
        <p role="status" className={styles.note}>
          {`The history is in: ${countOf(found.activities_created, 'new activity', 'new activities')}, ${found.activities_updated} changed, ${found.activities_unchanged} unchanged${found.activities_deleted > 0 ? `, ${found.activities_deleted} no longer there` : ''}, and ${countOf(found.wellness_created, 'new wellness day', 'new wellness days')}.`}
        </p>
      )}
      {state.phase === 'finishing' && (
        <p className={styles.note}>
          You can leave this page. What is fetched stays, and every sync carries
          on with what waits.
        </p>
      )}
    </div>
  )
}
