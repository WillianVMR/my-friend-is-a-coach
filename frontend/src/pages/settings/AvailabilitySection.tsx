import { useQueryClient } from '@tanstack/react-query'
import { useId, useRef, useState, type FormEvent, type RefObject } from 'react'
import {
  availabilityKey,
  saveAvailability,
  useAvailability,
  type Availability,
} from '../../api/availability'
import { askPlanAgain } from '../../api/plan'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { useWords } from '../../words/useLanguage'
import { standingAlone, weekdayNow } from '../planning/words'
import { availabilityWords } from './availabilityWords'
import { useReturnFocus } from './returnFocus'
import { sectionName, type SectionId } from './sections'
import { SingleDays } from './SingleDays'
import styles from './settings.module.css'
import { settingsWords } from './settingsWords'
import { sentWeek, storedWeek, type WeekDraft } from './weekDraft'
import { WeekForm } from './WeekForm'
import { windowInWords } from './windows'

/**
 * When the athlete can train: the windows of each day of the week, on their
 * own clock, and the limits on the week (spec 3 and 4.4).
 *
 * The server says everything that is worked out here: whether a week can be,
 * the order of the windows, and what they add up to.
 */
export function AvailabilitySection() {
  const words = useWords(availabilityWords)
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const asked = useAvailability()

  return (
    <section
      id={'availability' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('availability')}
      </h2>
      <p className={styles.lede}>{words.lede}</p>
      <p className={styles.ledeNote}>{words.whatReadsThem}</p>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : asked.data.timezone === null ? (
        <p className={styles.note}>{words.importFirst}</p>
      ) : (
        <Standing
          availability={asked.data}
          timezone={asked.data.timezone}
          heading={heading}
        />
      )}
    </section>
  )
}

/** The week as stored, and the form it is changed in. */
function Standing({
  availability,
  timezone,
  heading,
}: {
  availability: Availability
  timezone: string
  /** The section's heading: where the focus goes when nothing nearer is there. */
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const words = useWords(availabilityWords)
  const shared = useWords(settingsWords)
  const client = useQueryClient()
  const changeButton = useRef<HTMLButtonElement>(null)
  const returnFocus = useReturnFocus(availabilityKey, availability)
  /** The form closes: the focus goes back to the button that opens it. */
  const closed = () =>
    returnFocus(
      () => changeButton.current,
      () => heading.current,
    )
  const [draft, setDraft] = useState<WeekDraft | null>(null)
  const [opened, setOpened] = useState(0)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState(false)

  const open = () => {
    setDraft(storedWeek(availability, opened + 1))
    setOpened(opened + 1)
    setFailure(null)
    setDone(false)
  }

  const cancel = () => {
    setDraft(null)
    setFailure(null)
    closed()
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (draft === null) return
    setSending(true)
    setFailure(null)
    try {
      const now = await saveAvailability(sentWeek(draft))
      // Show what the server answers: the week as it then stands.
      client.setQueryData<Availability>(availabilityKey, now)
      // A window that allows the bike may be what a week was still missing.
      askPlanAgain(client)
      setDone(true)
      setDraft(null)
      closed()
    } catch (error) {
      setFailure(error)
    } finally {
      setSending(false)
    }
  }

  return (
    <>
      <p className={styles.clock}>{words.clock(timezone)}</p>
      {draft === null ? (
        <>
          <Week availability={availability} />
          <button
            ref={changeButton}
            type="button"
            className={`button ${styles.changeWeek}`}
            onClick={open}
          >
            {words.changeWeek}
          </button>
        </>
      ) : (
        <WeekForm
          draft={draft}
          sending={sending}
          failure={failure}
          onType={(changes) =>
            setDraft((before) => before && { ...before, ...changes })
          }
          onSave={(event) => void save(event)}
          onCancel={cancel}
        />
      )}
      <p role="status" className={styles.confirmed}>
        {done ? shared.saved : null}
      </p>
      <SingleDays />
    </>
  )
}

/** The week as stored: each day's windows, and the limits. */
function Week({ availability }: { availability: Availability }) {
  const words = useWords(availabilityWords)
  const weekId = useId()
  const limitsId = useId()
  const hours = availability.weekly_hours_max

  return (
    <>
      <h3 id={weekId} className={styles.subheading}>
        {words.week}
      </h3>
      <ul aria-labelledby={weekId} className={styles.week}>
        {availability.week.map(({ day, windows }) => {
          const name = standingAlone(weekdayNow(day))
          return (
            <li key={day} className={styles.weekday}>
              <span className={styles.weekdayName}>{name}</span>
              {windows.length === 0 ? (
                <span className={styles.since}>{words.noWindow}</span>
              ) : (
                <ul aria-label={name} className={styles.windows}>
                  {windows.map((one) => (
                    <li key={one.start}>{windowInWords(one)}</li>
                  ))}
                </ul>
              )}
            </li>
          )
        })}
      </ul>

      <h3 id={limitsId} className={`${styles.subheading} ${styles.limitsName}`}>
        {words.limits}
      </h3>
      <ul aria-labelledby={limitsId} className={styles.limits}>
        <li>{words.sessionsADay(availability.max_sessions_per_day)}</li>
        <li>
          {hours === null ? words.noWeeklyHours : words.weeklyHours(hours)}
        </li>
        <li>{words.windowsAddUp(availability.windows_seconds)}</li>
      </ul>
    </>
  )
}
