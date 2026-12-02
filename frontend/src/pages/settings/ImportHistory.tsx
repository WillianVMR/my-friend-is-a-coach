import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { explain } from '../../api/explain'
import {
  askAgainAfterSync,
  HISTORY_MONTHS,
  importHistory,
  LeftUnfinished,
  type Waiting,
} from '../../api/sync'
import type { Backfill } from '../../api/types'
import { countOf } from '../../format'
import styles from './settings.module.css'
import { waits } from './waits'

type State =
  | { phase: 'idle' }
  | { phase: 'importing' }
  | { phase: 'finishing'; waiting: Waiting }
  | { phase: 'done'; everything: boolean }
  | { phase: 'failed'; error: unknown }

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

  const busy = state.phase === 'importing' || state.phase === 'finishing'

  async function start() {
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
      )
      setState({
        phase: 'done',
        everything: left.streams === 0 && left.numbers === 0,
      })
    } catch (error) {
      setState({ phase: 'failed', error })
    } finally {
      onBusy(false)
      // Whatever happened, the state may have changed, and much else with it.
      askAgainAfterSync(client)
    }
  }

  return (
    <div className={styles.block}>
      <h3 className={styles.subheading}>History</h3>
      <p className={styles.aside}>
        An import asks Intervals.icu about the last {HISTORY_MONTHS} months
        again. It brings in what a sync does not reach, and the same history
        twice changes nothing.
      </p>
      <div className={styles.sync}>
        <button
          type="button"
          className="button"
          disabled={held || busy}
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
        {state.phase === 'failed' && (
          <p role="alert" className={styles.failure}>
            {state.error instanceof LeftUnfinished
              ? `The history is in. What was left could not be finished: ${explain(state.error.reason)} Sync now carries on.`
              : explain(state.error)}
          </p>
        )}
      </div>
      {found && (
        <p role="status" className={styles.note}>
          {`The history is in: ${countOf(found.activities_created, 'new activity', 'new activities')}, ${found.activities_updated} changed, ${found.activities_unchanged} unchanged, and ${countOf(found.wellness_created, 'new wellness day', 'new wellness days')}.`}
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
