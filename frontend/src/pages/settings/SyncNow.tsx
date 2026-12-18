import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { explain } from '../../api/explain'
import {
  askAgainAfterSync,
  LeftUnfinished,
  syncNow,
  type Waiting,
} from '../../api/sync'
import styles from './settings.module.css'
import { waits } from './waits'

type State =
  | { phase: 'idle' }
  | { phase: 'syncing' }
  | { phase: 'finishing'; waiting: Waiting }
  | { phase: 'done'; everything: boolean }
  | { phase: 'failed'; error: unknown }

/**
 * The button that brings in what is new since the last sync, and says how
 * that is going.
 *
 * `held` is true while a history import runs, and `onBusy` tells the section
 * while a sync does, so that only one of the two runs at a time.
 */
export function SyncNow({
  connected,
  held,
  onBusy,
}: {
  connected: boolean
  held: boolean
  onBusy: (busy: boolean) => void
}) {
  const client = useQueryClient()
  const [state, setState] = useState<State>({ phase: 'idle' })
  // Leaving the screen stops the waiting, not a call that is already on its way.
  const leaving = useRef<AbortController | null>(null)
  useEffect(() => () => leaving.current?.abort(), [])
  // When an import starts, what this button last said is no longer what
  // stands. Done while rendering, as the import's start is seen here.
  const [heldBefore, setHeldBefore] = useState(held)
  if (held !== heldBefore) {
    setHeldBefore(held)
    if (held) setState({ phase: 'idle' })
  }

  const busy = state.phase === 'syncing' || state.phase === 'finishing'

  async function sync() {
    const controller = new AbortController()
    leaving.current = controller
    setState({ phase: 'syncing' })
    onBusy(true)
    try {
      const left = await syncNow(
        client,
        (waiting) => setState({ phase: 'finishing', waiting }),
        controller.signal,
      )
      setState({
        phase: 'done',
        everything: left.streams === 0 && left.laps === 0 && left.numbers === 0,
      })
    } catch (error) {
      setState({ phase: 'failed', error })
    } finally {
      onBusy(false)
      // Whatever happened, the state on this card may have changed, and after
      // a sync so may much else.
      askAgainAfterSync(client)
    }
  }

  return (
    <div className={styles.sync}>
      <button
        type="button"
        className="button"
        disabled={!connected || held || busy}
        onClick={() => void sync()}
      >
        {busy ? 'Syncing\u2026' : 'Sync now'}
      </button>
      {state.phase === 'syncing' && (
        <p role="status" className={styles.progress}>
          Asking Intervals.icu what has changed.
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
            ? 'Synced.'
            : 'Synced, but not everything could be finished. Try again later.'}
        </p>
      )}
      {state.phase === 'failed' && (
        <p role="alert" className={styles.failure}>
          {state.error instanceof LeftUnfinished
            ? `The sync went through. What was left could not be finished: ${explain(state.error.reason)}`
            : explain(state.error)}
        </p>
      )}
    </div>
  )
}
