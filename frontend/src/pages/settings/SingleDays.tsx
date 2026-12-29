import { useQueryClient } from '@tanstack/react-query'
import { useId, useRef, useState, type FormEvent, type RefObject } from 'react'
import { explain } from '../../api/explain'
import {
  clearOverride,
  overridesKey,
  setOverride,
  useOverrides,
  type AvailabilityOverrides,
} from '../../api/overrides'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatDayInFull } from '../../format'
import { useWords } from '../../words/useLanguage'
import { standingAlone } from '../planning/words'
import { DayForm, type DayDraft } from './DayForm'
import { useReturnFocus } from './returnFocus'
import styles from './settings.module.css'
import { settingsWords } from './settingsWords'
import { singleDaysWords } from './singleDaysWords'
import { sentWindows, storedWindows, windowInWords } from './windows'

/**
 * Single days of the calendar that differ from their weekday in the weekly
 * template: other windows, or none (spec 3). They load and fail by themselves,
 * under the week, and the week stands whatever becomes of them.
 *
 * The server says which days may be set, whether their windows can be, and
 * which days are listed, in what order.
 */
export function SingleDays() {
  const words = useWords(singleDaysWords)
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const asked = useOverrides()

  return (
    <div
      role="group"
      aria-labelledby={headingId}
      className={`${styles.block} ${styles.singleDays}`}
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
        <Days overrides={asked.data} headingId={headingId} heading={heading} />
      )}
    </div>
  )
}

/** A day that could not be given back, so that the server's sentence stands beside it. */
interface Refusal {
  day: string
  error: unknown
}

/** What was done last, to announce: a day saved, or the day given back to the week. */
type Done = 'saved' | { givenBack: string }

function Days({
  overrides,
  headingId,
  heading,
}: {
  overrides: AvailabilityOverrides
  headingId: string
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const words = useWords(singleDaysWords)
  const shared = useWords(settingsWords)
  const client = useQueryClient()
  const list = useRef<HTMLUListElement>(null)
  const addButton = useRef<HTMLButtonElement>(null)
  const [draft, setDraft] = useState<DayDraft | null>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [clearing, setClearing] = useState<string | null>(null)
  const [refusal, setRefusal] = useState<Refusal | null>(null)
  const [done, setDone] = useState<Done | null>(null)
  const returnFocus = useReturnFocus(overridesKey, overrides)

  /** The day's Change button, found when it is time. */
  const changeOf = (day: string) => () =>
    list.current?.querySelector<HTMLElement>(`[data-change="${day}"]`) ?? null

  /** The form closes: the focus goes back to the button that opens it. */
  const closed = (form: DayDraft) =>
    returnFocus(
      form.day === null ? () => addButton.current : changeOf(form.day),
      () => heading.current,
    )

  const open = (day: string | null) => {
    const stored = overrides.overrides.find((one) => one.date === day)
    setDraft((before) => ({
      day,
      date: '',
      windows: storedWindows(stored?.windows ?? []),
      opened: (before?.opened ?? 0) + 1,
    }))
    setFailure(null)
    setRefusal(null)
    setDone(null)
  }

  const cancel = () => {
    if (draft === null) return
    setDraft(null)
    setFailure(null)
    closed(draft)
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (draft === null) return
    setSending(true)
    setFailure(null)
    try {
      const now = await setOverride(draft.day ?? draft.date, {
        windows: sentWindows(draft.windows),
      })
      // Show what the server answers: the days as they then stand.
      client.setQueryData<AvailabilityOverrides>(overridesKey, now)
      setDone('saved')
      setDraft(null)
      closed(draft)
    } catch (error) {
      setFailure(error)
    } finally {
      setSending(false)
    }
  }

  /** Give a day back to the week: the click is the confirmation, so nothing is asked. */
  async function clear(day: string) {
    setClearing(day)
    setRefusal(null)
    setDone(null)
    try {
      const now = await clearOverride(day)
      client.setQueryData<AvailabilityOverrides>(overridesKey, now)
      setDone({ givenBack: day })
      // The day's buttons are gone with it.
      returnFocus(() => heading.current)
    } catch (error) {
      setRefusal({ day, error })
    } finally {
      setClearing(null)
    }
  }

  const form = (one: DayDraft) => (
    <DayForm
      draft={one}
      today={overrides.today}
      lastDay={overrides.last_day}
      // Two date strings compared, nothing worked out.
      differs={
        one.day === null &&
        overrides.overrides.some((stored) => stored.date === one.date)
      }
      sending={sending}
      failure={failure}
      onType={(changes) =>
        setDraft((before) => before && { ...before, ...changes })
      }
      onSave={(event) => void save(event)}
      onCancel={cancel}
    />
  )
  const busy = clearing !== null || sending

  return (
    <>
      {overrides.overrides.length === 0 ? (
        <p className={styles.since}>{words.none}</p>
      ) : (
        <ul ref={list} aria-labelledby={headingId} className={styles.days}>
          {overrides.overrides.map(({ date, windows }) => {
            const name = standingAlone(formatDayInFull(date))
            if (draft !== null && draft.day === date) {
              return (
                <li key={date} className={styles.dayChanging}>
                  {form(draft)}
                </li>
              )
            }
            return (
              <li key={date} className={styles.day}>
                <span className={styles.weekdayName}>{name}</span>
                {windows.length === 0 ? (
                  <span className={styles.since}>{words.notAvailable}</span>
                ) : (
                  <ul aria-label={name} className={styles.windows}>
                    {windows.map((one) => (
                      <li key={one.start}>{windowInWords(one)}</li>
                    ))}
                  </ul>
                )}
                <div className={styles.dayButtons}>
                  <button
                    type="button"
                    data-change={date}
                    className={styles.quiet}
                    disabled={busy}
                    onClick={() => open(date)}
                  >
                    {words.change(date)}
                  </button>
                  <button
                    type="button"
                    className={styles.quiet}
                    disabled={busy}
                    onClick={() => void clear(date)}
                  >
                    {words.backToTheWeek(date)}
                  </button>
                </div>
                {refusal !== null && refusal.day === date && (
                  <p role="alert" className={styles.failure}>
                    {explain(refusal.error)}
                  </p>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {draft !== null && draft.day === null ? (
        form(draft)
      ) : (
        <button
          ref={addButton}
          type="button"
          className={`button ${styles.addDay}`}
          disabled={busy}
          onClick={() => open(null)}
        >
          {words.add}
        </button>
      )}
      <p role="status" className={styles.confirmed}>
        {done === 'saved'
          ? shared.saved
          : done && words.givenBack(done.givenBack)}
      </p>
    </>
  )
}
