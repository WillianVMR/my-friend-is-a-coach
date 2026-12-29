import { useId, type FormEvent } from 'react'
import { explain } from '../../api/explain'
import type { GoalBounds } from '../../api/goals'
import { useWords } from '../../words/useLanguage'
import { markerFormWords } from './goalFormWords'
import { markerChoiceWords, setGoalWords } from './goalWords'
import type { MarkerDraft } from './markerDraft'
import styles from './settings.module.css'
import { settingsWords } from './settingsWords'
import { isPace, thresholdUnitWords, typingHintNow } from './thresholdWords'

/**
 * The one form a marker goal is set or changed in. It checks nothing itself:
 * the server says what cannot be, in its own sentence, and what was typed
 * stays. Every threshold, length and bound offered is the server's.
 */
export function MarkerForm({
  draft,
  today,
  lastDay,
  bounds,
  sending,
  failure,
  onType,
  onLength,
  onSave,
  onCancel,
}: {
  draft: MarkerDraft
  /** The first and the last day a goal may be on, as the server says. */
  today: string
  lastDay: string | null
  /** The thresholds a marker goal may raise and the lengths of its block, as the server says. */
  bounds: GoalBounds
  sending: boolean
  failure: unknown
  onType: (changes: Partial<MarkerDraft>) => void
  /** A length chosen: the draft says what else follows from it. */
  onLength: (weeks: number) => void
  onSave: (event: FormEvent) => void
  onCancel: () => void
}) {
  const shared = useWords(settingsWords)
  const set = useWords(setGoalWords)
  const words = useWords(markerFormWords)
  const choices = useWords(markerChoiceWords)
  const units = useWords(thresholdUnitWords)
  const markerName = useId()
  const weeksName = useId()
  const dayId = useId()
  const dayHintId = useId()
  const targetId = useId()
  const targetHintId = useId()
  const chosen = bounds.markers.find((one) => one.marker === draft.marker)
  // The whole numbers from the server's least to its most: a list, not a rule.
  const lengths = Array.from(
    {
      length: Math.max(0, bounds.focus_weeks.max - bounds.focus_weeks.min + 1),
    },
    (_, index) => bounds.focus_weeks.min + index,
  )

  return (
    <form
      key={draft.opened}
      aria-label={draft.id === null ? set.marker : words.change}
      className={styles.confirming}
      // The server says whether a marker goal can be, in its own sentence.
      noValidate
      onSubmit={onSave}
    >
      <fieldset className={`${styles.priorities} ${styles.whole}`}>
        <legend>{words.threshold}</legend>
        <div className={styles.choices}>
          {bounds.markers.map((one) => (
            <label key={one.marker} className={styles.choice}>
              <input
                type="radio"
                name={markerName}
                value={one.marker}
                checked={draft.marker === one.marker}
                // The form opens on the threshold chosen.
                autoFocus={draft.marker === one.marker}
                onChange={() => onType({ marker: one.marker })}
              />
              {choices[one.marker]}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset className={`${styles.priorities} ${styles.whole}`}>
        <legend>{words.focusBlock}</legend>
        <div className={styles.choices}>
          {lengths.map((weeks) => (
            <label key={weeks} className={styles.choice}>
              <input
                type="radio"
                name={weeksName}
                value={weeks}
                checked={draft.focusWeeks === weeks}
                onChange={() => onLength(weeks)}
              />
              {words.weeks(weeks)}
            </label>
          ))}
        </div>
      </fieldset>
      <div className={styles.field}>
        <label htmlFor={dayId}>{words.testWeek}</label>
        <input
          id={dayId}
          className={styles.input}
          type="date"
          min={today}
          max={lastDay ?? undefined}
          value={draft.date}
          aria-describedby={dayHintId}
          onChange={(event) =>
            onType({ date: event.target.value, dateTyped: true })
          }
        />
        <p id={dayHintId} className={styles.hint}>
          {words.testWeekHint}
        </p>
      </div>
      <div className={styles.field}>
        <label htmlFor={targetId}>{words.target(units[draft.marker])}</label>
        {isPace(draft.marker) ? (
          // Text, sent as typed: the server reads a pace, as in the
          // Thresholds section.
          <input
            id={targetId}
            className={styles.input}
            type="text"
            autoComplete="off"
            spellCheck={false}
            value={draft.target}
            aria-describedby={chosen ? targetHintId : undefined}
            onChange={(event) => onType({ target: event.target.value })}
          />
        ) : (
          <input
            id={targetId}
            className={styles.input}
            type="number"
            inputMode="numeric"
            min={chosen?.lowest}
            max={chosen?.highest}
            step={1}
            value={draft.target}
            aria-describedby={chosen ? targetHintId : undefined}
            onChange={(event) => onType({ target: event.target.value })}
          />
        )}
        {chosen && (
          <p id={targetHintId} className={styles.hint}>
            {typingHintNow(chosen.marker, chosen.lowest, chosen.highest)}
          </p>
        )}
      </div>
      <div className={styles.confirmingButtons}>
        <button
          type="submit"
          className="button"
          // A day the browser holds no date for cannot be sent at all.
          disabled={sending || draft.date === ''}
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
