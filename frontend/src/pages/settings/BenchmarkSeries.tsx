import { useQueryClient } from '@tanstack/react-query'
import { useId, useRef, useState, type RefObject } from 'react'
import {
  benchmarkSeriesKey,
  endBenchmarkSeries,
  startBenchmarkSeries,
  useBenchmarkSeries,
  type BenchmarkSeriesState,
} from '../../api/benchmarks'
import { explain } from '../../api/explain'
import { ApiError } from '../../api/http'
import { askPlanAgain } from '../../api/plan'
import { askBenchmarksAgain } from '../../api/stats'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatWatts } from '../../format'
import { frameWords } from '../../layout/frameWords'
import { useWords } from '../../words/useLanguage'
import { editorWords } from '../planning/editorWords'
import { benchmarkSeriesWords } from './benchmarkSeriesWords'
import { useReturnFocus } from './returnFocus'
import { BENCHMARK_SERIES } from './sections'
import styles from './settings.module.css'

/**
 * The series of the benchmark ride, at the end of the Thresholds section: its
 * watts come from the FTP it was started with. It loads and fails by itself,
 * and the thresholds stand whatever becomes of it.
 *
 * The server says whether one can start, what there is to know of the open
 * one and whether it takes a ride; nothing here is compared or worked out.
 */
export function BenchmarkSeries() {
  const words = useWords(benchmarkSeriesWords)
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const asked = useBenchmarkSeries()

  return (
    <div
      role="group"
      id={BENCHMARK_SERIES}
      aria-labelledby={headingId}
      className={`${styles.block} ${styles.reached}`}
    >
      <h3
        ref={heading}
        id={headingId}
        className={`${styles.subheading} ${styles.focusable}`}
        tabIndex={-1}
      >
        {words.heading}
      </h3>
      <p className={styles.aside}>{words.explained}</p>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : (
        <Series state={asked.data} heading={heading} />
      )}
    </div>
  )
}

/** What a button here does. */
type Write = 'start' | 'end'

const SEND = { start: startBenchmarkSeries, end: endBenchmarkSeries }

/** The button when it can be pressed: a disabled one does not take the focus. */
const pressable = (button: RefObject<HTMLButtonElement | null>) => () =>
  button.current?.disabled === false ? button.current : null

function Series({
  state,
  heading,
}: {
  state: BenchmarkSeriesState
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const words = useWords(benchmarkSeriesWords)
  const { planning } = useWords(frameWords)
  const { addSession } = useWords(editorWords)
  const client = useQueryClient()
  const whyNotId = useId()
  const startButton = useRef<HTMLButtonElement>(null)
  const endButton = useRef<HTMLButtonElement>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState<Write | null>(null)
  const returnFocus = useReturnFocus(benchmarkSeriesKey, state)
  const { open, earlier } = state

  async function send(write: Write) {
    setSending(true)
    setFailure(null)
    setDone(null)
    try {
      const now = await SEND[write]()
      client.setQueryData<BenchmarkSeriesState>(benchmarkSeriesKey, now)
      setDone(write)
      // Whether a week may hold a benchmark ride follows from the series.
      askPlanAgain(client)
      askBenchmarksAgain(client)
    } catch (error) {
      setFailure(error)
      // Refused: what is shown may no longer be what stands. The buttons wait
      // for it, so that the focus goes to one that is still there.
      if (error instanceof ApiError) {
        await client.invalidateQueries({ queryKey: benchmarkSeriesKey })
      }
    } finally {
      setSending(false)
      // Both buttons waited, and the one that ends a series may be gone.
      const pressed = write === 'start' ? startButton : endButton
      returnFocus(
        pressable(pressed),
        pressable(startButton),
        () => heading.current,
      )
    }
  }

  return (
    <>
      {open === null ? (
        <p className={styles.since}>{words.none}</p>
      ) : (
        <p className={styles.since}>
          {words.running(
            open.started_on,
            formatWatts(open.steady_w),
            formatWatts(open.ftp_w),
          )}
        </p>
      )}
      {open?.note != null && <p className={styles.reminder}>{open.note}</p>}
      {open?.takes_a_ride === true && (
        <p className={styles.reminder}>
          {words.addItsRide(planning, addSession)}
        </p>
      )}
      {state.no_ftp !== null && (
        <p id={whyNotId} className={styles.reminder}>
          {state.no_ftp}
        </p>
      )}
      <div className={`${styles.confirmingButtons} ${styles.addDay}`}>
        <button
          ref={startButton}
          type="button"
          className="button"
          disabled={!state.can_start || sending}
          aria-describedby={state.no_ftp === null ? undefined : whyNotId}
          onClick={() => void send('start')}
        >
          {open === null ? words.start : words.startNew}
        </button>
        {open !== null && (
          <button
            ref={endButton}
            type="button"
            className={styles.quiet}
            disabled={sending}
            onClick={() => void send('end')}
          >
            {words.end}
          </button>
        )}
      </div>
      {failure !== null && (
        <p role="alert" className={styles.failure}>
          {explain(failure)}
        </p>
      )}
      {done !== null && (
        <p role="status" className={styles.confirmed}>
          {done === 'start' ? words.started : words.ended}
        </p>
      )}
      {earlier.length > 0 && (
        <details className={styles.earlier}>
          <summary>{words.earlier}</summary>
          <ul>
            {earlier.map(
              (one) =>
                // Every earlier series has ended.
                one.ended_on !== null && (
                  <li key={one.id}>
                    {words.before(
                      one.started_on,
                      one.ended_on,
                      formatWatts(one.steady_w),
                      formatWatts(one.ftp_w),
                    )}
                  </li>
                ),
            )}
          </ul>
        </details>
      )}
    </>
  )
}
