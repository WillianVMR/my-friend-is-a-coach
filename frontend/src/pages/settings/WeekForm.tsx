import { useEffect, useId, useRef, type FormEvent } from 'react'
import { explain } from '../../api/explain'
import type { Weekday } from '../../api/types'
import { useWords } from '../../words/useLanguage'
import { standingAlone, weekdayNow } from '../planning/words'
import { availabilityWords } from './availabilityWords'
import { decimalHintWords } from './decimalHintWords'
import styles from './settings.module.css'
import { settingsWords } from './settingsWords'
import { weekHasEmptyTime, type WeekDraft } from './weekDraft'
import type { WindowDraft } from './windows'
import { WindowRows } from './WindowRows'
import { windowRowsWords } from './windowRowsWords'

const SESSIONS = [1, 2] as const

/**
 * The one form the week and its limits are changed in. It checks nothing
 * itself: the server says what cannot be, in its own sentence, which names
 * the day, and what was typed stays.
 */
export function WeekForm({
  draft,
  sending,
  failure,
  onType,
  onSave,
  onCancel,
}: {
  draft: WeekDraft
  sending: boolean
  failure: unknown
  onType: (changes: Partial<WeekDraft>) => void
  onSave: (event: FormEvent) => void
  onCancel: () => void
}) {
  const words = useWords(availabilityWords)
  const shared = useWords(settingsWords)
  const rows = useWords(windowRowsWords)
  const hints = useWords(decimalHintWords)
  const form = useRef<HTMLFormElement>(null)
  const hoursId = useId()
  const hoursHintId = useId()
  const sessionsName = useId()

  // The button that opened the form is gone: the focus goes to the form.
  useEffect(() => {
    form.current?.focus()
  }, [draft.opened])

  const setDay = (day: Weekday, windows: WindowDraft[]) =>
    onType({
      days: draft.days.map((one) =>
        one.day === day ? { ...one, windows } : one,
      ),
    })

  return (
    <form
      ref={form}
      key={draft.opened}
      aria-label={words.changeWeek}
      className={`${styles.confirming} ${styles.weekForm}`}
      tabIndex={-1}
      // The server says whether a week can be, in its own sentence.
      noValidate
      onSubmit={onSave}
    >
      <p className={`${styles.aside} ${styles.whole}`}>{rows.noSportTicked}</p>
      {draft.days.map(({ day, windows }) => (
        <fieldset key={day} className={`${styles.weekdayRows} ${styles.whole}`}>
          <legend>{standingAlone(weekdayNow(day))}</legend>
          <WindowRows
            name={weekdayNow(day)}
            windows={windows}
            disabled={sending}
            onChange={(changed) => setDay(day, changed)}
          />
        </fieldset>
      ))}
      <fieldset className={`${styles.priorities} ${styles.whole}`}>
        <legend>{words.sessionsADayAtMost}</legend>
        <div className={styles.choices}>
          {SESSIONS.map((sessions) => (
            <label key={sessions} className={styles.choice}>
              <input
                type="radio"
                name={sessionsName}
                value={sessions}
                checked={draft.sessions === sessions}
                onChange={() => onType({ sessions })}
              />
              {sessions}
            </label>
          ))}
        </div>
      </fieldset>
      <div className={`${styles.field} ${styles.whole}`}>
        <label htmlFor={hoursId}>{words.weeklyHoursAtMost}</label>
        {/* Text, not a number field: whatever is typed reaches the server, which says what it makes of it. */}
        <input
          id={hoursId}
          className={`${styles.input} ${styles.hoursInput}`}
          type="text"
          inputMode="decimal"
          autoComplete="off"
          value={draft.weeklyHours}
          aria-describedby={hoursHintId}
          onChange={(event) => onType({ weeklyHours: event.target.value })}
        />
        <p id={hoursHintId} className={styles.hint}>
          {hints.weeklyHours}
        </p>
      </div>
      <div className={styles.confirmingButtons}>
        <button
          type="submit"
          className="button"
          // A time the browser holds nothing for cannot be sent at all.
          disabled={sending || weekHasEmptyTime(draft)}
        >
          {shared.save}
        </button>
        <button
          type="button"
          className={styles.quiet}
          disabled={sending}
          onClick={onCancel}
        >
          {shared.cancel}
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
