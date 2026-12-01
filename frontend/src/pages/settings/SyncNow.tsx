import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { explain } from '../../api/explain'
import {
  LeftUnfinished,
  syncNow,
  syncStatusKey,
  type Waiting,
} from '../../api/sync'
import { thresholdProposalsKey, thresholdsKey } from '../../api/thresholds'
import styles from './settings.module.css'
import { waits } from './waits'

type State =
  | { phase: 'idle' }
  | { phase: 'syncing' }
  | { phase: 'finishing'; waiting: Waiting }
  | { phase: 'done'; everything: boolean }
  | { phase: 'failed'; error: unknown }

/** The button that brings in what is new since the last sync, and says how that is going. */
export function SyncNow({ connected }: { connected: boolean }) {
  const client = useQueryClient()
  const [state, setState] = useState<State>({ phase: 'idle' })
  // Leaving the screen stops the waiting, not a call that is already on its way.
  const leaving = useRef<AbortController | null>(null)
  useEffect(() => () => leaving.current?.abort(), [])

  const busy = state.phase === 'syncing' || state.phase === 'finishing'

  async function sync() {
    const controller = new AbortController()
    leaving.current = controller
    setState({ phase: 'syncing' })
    try {
      const left = await syncNow(
        client,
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
      // Whatever happened, the state on this card may have changed, and after
      // a sync so may every number the Statistics screen shows, every
      // activity on the Calendar and the page of any one of them. So may the
      // thresholds, which have an athlete only after the first sync, and what
      // the rides show, which new rides and their numbers change. Not what
      // Intervals.icu holds: a sync does not change it, and asking calls
      // Intervals.icu.
      void client.invalidateQueries({ queryKey: syncStatusKey })
      void client.invalidateQueries({ queryKey: ['stats'] })
      void client.invalidateQueries({ queryKey: ['calendar'] })
      void client.invalidateQueries({ queryKey: ['activities'] })
      void client.invalidateQueries({ queryKey: thresholdsKey })
      void client.invalidateQueries({ queryKey: thresholdProposalsKey })
    }
  }

  return (
    <div className={styles.sync}>
      <button
        type="button"
        className="button"
        disabled={!connected || busy}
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
