import { useEffect, useId, useRef, type FormEvent } from 'react'
import { explain } from '../../api/explain'
import { formatDayInFull } from '../../format'
import styles from './settings.module.css'
import { hasEmptyTime, type WindowDraft } from './windows'
import { WindowRows } from './WindowRows'

/** What stands in the form of a single day: its date and its rows as typed, nothing read into them. */
export interface DayDraft {
  /** The day being changed, as the server gave it; null while a new day is added. */
  day: string | null
  /** The date as the field holds it, for a new day: "YYYY-MM-DD", or empty. */
  date: string
  windows: WindowDraft[]
  /** Counts the times a form was opened, so that each opening is a new form. */
  opened: number
}

/**
 * The one form a single day is added or changed in. It checks nothing itself:
 * the server says what cannot be, in its own sentence, and what was typed
 * stays.
 */
export function DayForm({
  draft,
  today,
  lastDay,
  differs,
  sending,
  failure,
  onType,
  onSave,
  onCancel,
}: {
  draft: DayDraft
  /** The first and the last day that may be set, as the server says. */
  today: string | null
  lastDay: string | null
  /** Whether the date chosen for a new day is one that already differs. */
  differs: boolean
  sending: boolean
  failure: unknown
  onType: (changes: Partial<DayDraft>) => void
  onSave: (event: FormEvent) => void
  onCancel: () => void
}) {
  const form = useRef<HTMLFormElement>(null)
  const dayId = useId()
  const differsId = useId()
  const changing = draft.day

  // Changing a day: the button that opened the form is gone, so the focus goes to the form.
  useEffect(() => {
    if (changing !== null) form.current?.focus()
  }, [changing, draft.opened])

  return (
    <form
      ref={form}
      key={draft.opened}
      aria-label={
        changing === null ? 'Add a day' : `Change ${formatDayInFull(changing)}`
      }
      className={`${styles.confirming} ${styles.dayForm}`}
      tabIndex={-1}
      // The server says whether a day can be, in its own sentence.
      noValidate
      onSubmit={onSave}
    >
      {changing === null ? (
        <div className={`${styles.field} ${styles.whole}`}>
          <label htmlFor={dayId}>Day</label>
          <input
            id={dayId}
            className={`${styles.input} ${styles.dayInput}`}
            type="date"
            autoFocus
            min={today ?? undefined}
            max={lastDay ?? undefined}
            value={draft.date}
            aria-describedby={differs ? differsId : undefined}
            onChange={(event) => onType({ date: event.target.value })}
          />
          {differs && (
            <p id={differsId} className={styles.hint}>
              This day already differs from the usual week. Saving replaces what
              it has.
            </p>
          )}
        </div>
      ) : (
        <p className={`${styles.dayName} ${styles.whole}`}>
          {formatDayInFull(changing)}
        </p>
      )}
      <p className={`${styles.aside} ${styles.whole}`}>
        A day saved with no window is a day you are not available.
      </p>
      <p className={`${styles.aside} ${styles.whole}`}>
        No sport ticked: the window is for any sport.
      </p>
      <div className={`${styles.dayRows} ${styles.whole}`}>
        <WindowRows
          name={changing === null ? 'the day' : formatDayInFull(changing)}
          windows={draft.windows}
          disabled={sending}
          onChange={(windows) => onType({ windows })}
        />
      </div>
      <div className={styles.confirmingButtons}>
        <button
          type="submit"
          className="button"
          // A date or a time the browser holds nothing for cannot be sent at all.
          disabled={
            sending ||
            (changing === null && draft.date === '') ||
            hasEmptyTime(draft.windows)
          }
        >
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
