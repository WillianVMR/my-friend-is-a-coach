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
import { useWords } from '../../words/useLanguage'
import { MissingQuestion } from './MissingQuestion'
import styles from './settings.module.css'
import { importWords, syncWords } from './syncWords'
import { whatWaits } from './waits'

type State =
  | { phase: 'idle' }
  | { phase: 'importing' }
  | { phase: 'finishing'; waiting: Waiting }
  | { phase: 'done'; everything: boolean }
  | { phase: 'failed'; error: unknown }
  // Refused because stored activities are missing: the question is open.
  | { phase: 'asking'; error: ApiError; deletions: Deletions }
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
  const words = useWords(importWords)
  const { fetchingTheRest } = useWords(syncWords)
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
              error,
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
        {words.heading}
      </h3>
      <p className={styles.aside}>{words.about(HISTORY_MONTHS)}</p>
      <div className={styles.sync}>
        <button
          ref={button}
          type="button"
          className="button"
          disabled={held || busy || asking}
          onClick={() => void start()}
        >
          {busy ? words.importing : words.start}
        </button>
        {state.phase === 'importing' && (
          <p role="status" className={styles.progress}>
            {words.asking(HISTORY_MONTHS)}
          </p>
        )}
        {state.phase === 'finishing' && (
          <p role="status" className={styles.progress}>
            {[
              fetchingTheRest,
              ...whatWaits(state.waiting).map(({ sentence }) => sentence),
            ].join(' ')}
          </p>
        )}
        {state.phase === 'done' && (
          <p role="status" className={styles.progress}>
            {state.everything ? words.imported : words.notEverything}
          </p>
        )}
        {state.phase === 'left' && (
          <p role="status" className={styles.progress}>
            {words.nothingChanged}
          </p>
        )}
        {state.phase === 'failed' && (
          <p role="alert" className={styles.failure}>
            {state.error instanceof LeftUnfinished
              ? words.restFailed(explain(state.error.reason))
              : explain(state.error)}
          </p>
        )}
      </div>
      {state.phase === 'asking' && (
        <MissingQuestion
          said={explain(state.error)}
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
          {found.activities_deleted > 0
            ? words.foundWithGone(
                found.activities_created,
                found.activities_updated,
                found.activities_unchanged,
                found.activities_deleted,
                found.wellness_created,
              )
            : words.found(
                found.activities_created,
                found.activities_updated,
                found.activities_unchanged,
                found.wellness_created,
              )}
        </p>
      )}
      {state.phase === 'finishing' && (
        <p className={styles.note}>{words.canLeave}</p>
      )}
    </div>
  )
}
