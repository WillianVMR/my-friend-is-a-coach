import { useQueryClient } from '@tanstack/react-query'
import { useId, useRef, useState, type FormEvent, type RefObject } from 'react'
import { explain } from '../../api/explain'
import { askPlanAgain } from '../../api/plan'
import {
  preferencesKey,
  savePreferences,
  usePreferences,
  type EasyRides,
  type Preferences,
  type PreferencesSent,
} from '../../api/preferences'
import type { Weekday } from '../../api/types'
import { Figures } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { useReturnFocus } from './returnFocus'
import type { SectionId } from './sections'
import styles from './settings.module.css'
import { WEEKDAY_NAMES } from './weekdays'

/** Where easy rides are done, in words. */
const EASY_RIDES: Record<EasyRides, string> = {
  trainer: 'On the trainer',
  outdoor: 'Outdoors',
}

const WEEKDAYS = Object.keys(WEEKDAY_NAMES) as Weekday[]

const dayInWords = (day: Weekday | null) =>
  day === null ? 'No preference' : WEEKDAY_NAMES[day]

/**
 * How the athlete likes their week to go: the day of the long ride, a rest
 * day, and where easy rides are done (spec 3 and 4.4).
 *
 * The server says whether they can be: the form sends what is chosen, and
 * shows the server's sentence when it cannot.
 */
export function PreferencesSection() {
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const asked = usePreferences()

  return (
    <section
      id={'preferences' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        Preferences
      </h2>
      <p className={styles.lede}>
        How you like your week to go: the day of the long ride, a rest day, and
        where the easy rides are done.
      </p>
      <p className={styles.ledeNote}>
        Nothing reads the preferences yet: the plan that follows them comes in a
        later step.
      </p>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : !asked.data.athlete ? (
        <p className={styles.note}>
          Import the history first, under Intervals.icu above: the preferences
          belong to an athlete, and there is none before anything has come in.
        </p>
      ) : (
        <Standing preferences={asked.data} heading={heading} />
      )}
    </section>
  )
}

/** What stands in the form: the choices as made, and how many times it was opened. */
interface Draft extends PreferencesSent {
  opened: number
}

/** The preferences as stored, and the form they are changed in. */
function Standing({
  preferences,
  heading,
}: {
  preferences: Preferences
  /** The section's heading: where the focus goes when nothing nearer is there. */
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const client = useQueryClient()
  const changeButton = useRef<HTMLButtonElement>(null)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState(false)
  const returnFocus = useReturnFocus(preferencesKey, preferences)
  /** The form closes: the focus goes back to the button that opens it. */
  const closed = () =>
    returnFocus(
      () => changeButton.current,
      () => heading.current,
    )

  const open = () => {
    setDraft((before) => ({
      long_ride_day: preferences.long_ride_day,
      rest_day: preferences.rest_day,
      easy_rides: preferences.easy_rides,
      opened: (before?.opened ?? 0) + 1,
    }))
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
      const now = await savePreferences({
        long_ride_day: draft.long_ride_day,
        rest_day: draft.rest_day,
        easy_rides: draft.easy_rides,
      })
      // Show what the server answers: the preferences as they then stand.
      client.setQueryData<Preferences>(preferencesKey, now)
      // Easy rides outdoors need an LTHR.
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
      {draft === null ? (
        <>
          <Figures
            label="Your preferences"
            figures={[
              {
                name: 'Long ride',
                value: dayInWords(preferences.long_ride_day),
              },
              { name: 'Rest day', value: dayInWords(preferences.rest_day) },
              {
                name: 'Easy rides',
                value: EASY_RIDES[preferences.easy_rides],
              },
            ]}
          />
          <p className={styles.wish}>
            The rest day is a wish: the plan keeps it when the week allows. It
            is not a rule.
          </p>
          <button
            ref={changeButton}
            type="button"
            className="button"
            onClick={open}
          >
            Change the preferences
          </button>
        </>
      ) : (
        <PreferencesForm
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
        {done ? 'Saved.' : null}
      </p>
    </>
  )
}

/**
 * The one form the preferences are changed in. It checks nothing itself: the
 * same day for the long ride and the rest day is sent, and the server says
 * why it cannot be.
 */
function PreferencesForm({
  draft,
  sending,
  failure,
  onType,
  onSave,
  onCancel,
}: {
  draft: Draft
  sending: boolean
  failure: unknown
  onType: (changes: Partial<PreferencesSent>) => void
  onSave: (event: FormEvent) => void
  onCancel: () => void
}) {
  const longRideId = useId()
  const restDayId = useId()
  const restHintId = useId()
  const easyName = useId()

  const days = (
    <>
      <option value="">No preference</option>
      {WEEKDAYS.map((day) => (
        <option key={day} value={day}>
          {WEEKDAY_NAMES[day]}
        </option>
      ))}
    </>
  )
  const chosen = (value: string) => (value === '' ? null : (value as Weekday))

  return (
    <form
      key={draft.opened}
      aria-label="Change the preferences"
      className={styles.confirming}
      noValidate
      onSubmit={onSave}
    >
      <div className={styles.field}>
        <label htmlFor={longRideId}>Long ride</label>
        <select
          id={longRideId}
          className={`${styles.input} ${styles.select}`}
          autoFocus
          value={draft.long_ride_day ?? ''}
          onChange={(event) =>
            onType({ long_ride_day: chosen(event.target.value) })
          }
        >
          {days}
        </select>
      </div>
      <div className={styles.field}>
        <label htmlFor={restDayId}>Rest day</label>
        <select
          id={restDayId}
          className={`${styles.input} ${styles.select}`}
          value={draft.rest_day ?? ''}
          aria-describedby={restHintId}
          onChange={(event) => onType({ rest_day: chosen(event.target.value) })}
        >
          {days}
        </select>
        <p id={restHintId} className={styles.hint}>
          A wish: the plan keeps it when the week allows. It is not a rule.
        </p>
      </div>
      <fieldset className={`${styles.priorities} ${styles.whole}`}>
        <legend>Easy rides</legend>
        <div className={styles.choices}>
          {(Object.keys(EASY_RIDES) as EasyRides[]).map((where) => (
            <label key={where} className={styles.choice}>
              <input
                type="radio"
                name={easyName}
                value={where}
                checked={draft.easy_rides === where}
                onChange={() => onType({ easy_rides: where })}
              />
              {EASY_RIDES[where]}
            </label>
          ))}
        </div>
      </fieldset>
      <div className={styles.confirmingButtons}>
        <button type="submit" className="button" disabled={sending}>
          Save
        </button>
        <button
          type="button"
          className={styles.quiet}
          disabled={sending}
          onClick={onCancel}
        >
          Cancel
        </button>
      </div>
      {failure !== null && (
        <p role="alert" className={styles.failure}>
          {explain(failure)}
        </p>
      )}
    </form>
  )
}
