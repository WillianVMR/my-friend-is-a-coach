import { useId, type FormEvent } from 'react'
import { explain } from '../../api/explain'
import type { GoalPriority } from '../../api/goals'
import type { EventDraft } from './eventDraft'
import styles from './settings.module.css'

const PRIORITIES: GoalPriority[] = ['A', 'B', 'C']

/**
 * The one form an event is set or changed in. It checks nothing itself: the
 * server says what cannot be, in its own sentence, and what was typed stays.
 */
export function EventForm({
  draft,
  today,
  lastDay,
  sending,
  failure,
  onType,
  onSave,
  onCancel,
}: {
  draft: EventDraft
  /** The first and the last day an event may be on, as the server says. */
  today: string
  lastDay: string | null
  sending: boolean
  failure: unknown
  onType: (changes: Partial<EventDraft>) => void
  onSave: (event: FormEvent) => void
  onCancel: () => void
}) {
  const nameId = useId()
  const dayId = useId()
  const distanceId = useId()
  const distanceHintId = useId()
  const durationId = useId()
  const durationHintId = useId()
  const priorityHintId = useId()
  const priorityName = useId()

  return (
    <form
      key={draft.opened}
      aria-label={draft.id === null ? 'Set an event' : 'Change the event'}
      className={styles.confirming}
      // The server says whether an event can be, in its own sentence.
      noValidate
      onSubmit={onSave}
    >
      <div className={`${styles.field} ${styles.whole}`}>
        <label htmlFor={nameId}>Name</label>
        <input
          id={nameId}
          className={styles.input}
          type="text"
          autoComplete="off"
          autoFocus
          value={draft.name}
          onChange={(event) => onType({ name: event.target.value })}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor={dayId}>Day</label>
        <input
          id={dayId}
          className={styles.input}
          type="date"
          min={today}
          max={lastDay ?? undefined}
          value={draft.date}
          onChange={(event) => onType({ date: event.target.value })}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor={distanceId}>Distance, in km</label>
        {/* Text, not a number field: whatever is typed reaches the server, which says what it makes of it. */}
        <input
          id={distanceId}
          className={styles.input}
          type="text"
          inputMode="decimal"
          autoComplete="off"
          value={draft.distance}
          aria-describedby={distanceHintId}
          onChange={(event) => onType({ distance: event.target.value })}
        />
        <p id={distanceHintId} className={styles.hint}>
          A distance, a duration, or both. Decimals with a point, like 120.5.
        </p>
      </div>
      <div className={styles.field}>
        <label htmlFor={durationId}>Duration</label>
        <input
          id={durationId}
          className={styles.input}
          type="text"
          inputMode="numeric"
          autoComplete="off"
          value={draft.duration}
          aria-describedby={durationHintId}
          onChange={(event) => onType({ duration: event.target.value })}
        />
        <p id={durationHintId} className={styles.hint}>
          Hours and minutes, like 5:30.
        </p>
      </div>
      <fieldset
        className={`${styles.priorities} ${styles.whole}`}
        aria-describedby={priorityHintId}
      >
        <legend>Priority</legend>
        <div className={styles.choices}>
          {PRIORITIES.map((priority) => (
            <label key={priority} className={styles.choice}>
              <input
                type="radio"
                name={priorityName}
                value={priority}
                checked={draft.priority === priority}
                onChange={() => onType({ priority })}
              />
              {priority}
            </label>
          ))}
        </div>
        <p id={priorityHintId} className={styles.hint}>
          In the plan, an A event gets a full taper, a B event a short one, and
          a C event is trained through.
        </p>
      </fieldset>
      <p className={`${styles.aside} ${styles.whole}`}>
        Only cycling events can be set so far.
      </p>
      <div className={styles.confirmingButtons}>
        <button
          type="submit"
          className="button"
          // A day the browser holds no date for cannot be sent at all.
          disabled={sending || draft.date === ''}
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
