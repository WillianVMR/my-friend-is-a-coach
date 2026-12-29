import { useEffect, useId, useRef, type FormEvent } from 'react'
import { explain } from '../../api/explain'
import { formatDayInFull } from '../../format'
import { useWords } from '../../words/useLanguage'
import { standingAlone } from '../planning/words'
import styles from './settings.module.css'
import { settingsWords } from './settingsWords'
import { singleDaysWords } from './singleDaysWords'
import { hasEmptyTime, type WindowDraft } from './windows'
import { WindowRows } from './WindowRows'
import { windowRowsWords } from './windowRowsWords'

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
  const words = useWords(singleDaysWords)
  const shared = useWords(settingsWords)
  const rows = useWords(windowRowsWords)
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
      aria-label={changing === null ? words.add : words.changing(changing)}
      className={`${styles.confirming} ${styles.dayForm}`}
      tabIndex={-1}
      // The server says whether a day can be, in its own sentence.
      noValidate
      onSubmit={onSave}
    >
      {changing === null ? (
        <div className={`${styles.field} ${styles.whole}`}>
          <label htmlFor={dayId}>{words.day}</label>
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
              {words.differsAlready}
            </p>
          )}
        </div>
      ) : (
        <p className={`${styles.dayName} ${styles.whole}`}>
          {standingAlone(formatDayInFull(changing))}
        </p>
      )}
      <p className={`${styles.aside} ${styles.whole}`}>{words.noWindowSaved}</p>
      <p className={`${styles.aside} ${styles.whole}`}>{rows.noSportTicked}</p>
      <div className={`${styles.dayRows} ${styles.whole}`}>
        <WindowRows
          name={changing === null ? rows.theDay : formatDayInFull(changing)}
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
