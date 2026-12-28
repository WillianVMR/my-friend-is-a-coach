import { useId, type FormEvent } from 'react'
import { explain } from '../../api/explain'
import type {
  GoalBounds,
  GoalPriority,
  TriathlonFormatLegs,
} from '../../api/goals'
import { useWords } from '../../words/useLanguage'
import { decimalHintWords } from './decimalHintWords'
import type { EventDraft } from './eventDraft'
import {
  DISCIPLINES,
  disciplineWords,
  triathlonFormatWords,
} from './eventWords'
import { eventFormWords } from './goalFormWords'
import { eventPartWords, LEGS, setGoalWords } from './goalWords'
import { Legs } from './Legs'
import styles from './settings.module.css'
import { settingsWords } from './settingsWords'

const PRIORITIES: GoalPriority[] = ['A', 'B', 'C']

/** Where each leg of a custom triathlon is typed in the draft. */
const LEG_FIELDS = {
  swim_km: 'swim',
  bike_km: 'bike',
  run_km: 'run',
} as const

/**
 * The one form an event is set or changed in. It checks nothing itself: the
 * server says what cannot be, in its own sentence, and what was typed stays.
 */
export function EventForm({
  draft,
  today,
  lastDay,
  formats,
  lightDays,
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
  /** A triathlon's named formats and their legs, as the server lists them. */
  formats: TriathlonFormatLegs[]
  /** The lighter days a B event may have and its default, as the server says. */
  lightDays: GoalBounds['light_days']
  sending: boolean
  failure: unknown
  onType: (changes: Partial<EventDraft>) => void
  onSave: (event: FormEvent) => void
  onCancel: () => void
}) {
  const shared = useWords(settingsWords)
  const set = useWords(setGoalWords)
  const parts = useWords(eventPartWords)
  const words = useWords(eventFormWords)
  const hints = useWords(decimalHintWords)
  const disciplineNames = useWords(disciplineWords)
  const formatNames = useWords(triathlonFormatWords)
  const nameId = useId()
  const dayId = useId()
  const distanceId = useId()
  const distanceHintId = useId()
  const durationId = useId()
  const durationHintId = useId()
  const priorityHintId = useId()
  const priorityName = useId()
  const lightDaysName = useId()
  const lightDaysHintId = useId()
  const disciplineName = useId()
  const formatName = useId()
  const legIds = useId()
  const legHintId = useId()
  const triathlon = draft.discipline === 'triathlon'
  // The whole numbers from the server's least to its most: a list, not a rule.
  const lightDayChoices = Array.from(
    { length: Math.max(0, lightDays.max - lightDays.min + 1) },
    (_, index) => lightDays.min + index,
  )

  return (
    <form
      key={draft.opened}
      aria-label={draft.id === null ? set.event : words.change}
      className={styles.confirming}
      // The server says whether an event can be, in its own sentence.
      noValidate
      onSubmit={onSave}
    >
      <div className={`${styles.field} ${styles.whole}`}>
        <label htmlFor={nameId}>{words.name}</label>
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
        <label htmlFor={dayId}>{parts.day}</label>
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
      <fieldset className={`${styles.priorities} ${styles.whole}`}>
        <legend>{parts.discipline}</legend>
        <div className={styles.choices}>
          {DISCIPLINES.map((discipline) => (
            <label key={discipline} className={styles.choice}>
              <input
                type="radio"
                name={disciplineName}
                value={discipline}
                checked={draft.discipline === discipline}
                onChange={() => onType({ discipline })}
              />
              {disciplineNames[discipline]}
            </label>
          ))}
        </div>
      </fieldset>
      {triathlon && (
        <fieldset className={`${styles.priorities} ${styles.whole}`}>
          <legend>{parts.format}</legend>
          <div className={styles.formats}>
            {formats.map((one) => (
              <label key={one.id} className={styles.formatChoice}>
                <input
                  type="radio"
                  name={formatName}
                  value={one.id}
                  checked={draft.format === one.id}
                  onChange={() => onType({ format: one.id })}
                />
                <span>
                  <span className={styles.formatName}>
                    {formatNames[one.id]}
                  </span>{' '}
                  <span className={styles.formatLegs}>
                    <Legs legs={one} />
                  </span>
                </span>
              </label>
            ))}
            <label className={styles.formatChoice}>
              <input
                type="radio"
                name={formatName}
                value="custom"
                checked={draft.format === 'custom'}
                onChange={() => onType({ format: 'custom' })}
              />
              <span>
                <span className={styles.formatName}>{formatNames.custom}</span>{' '}
                <span className={styles.formatLegs}>{words.ownDistances}</span>
              </span>
            </label>
          </div>
        </fieldset>
      )}
      {triathlon && draft.format === 'custom' && (
        <>
          {LEGS.map((leg) => {
            const field = LEG_FIELDS[leg]
            const id = `${legIds}-${field}`
            return (
              <div key={leg} className={styles.field}>
                <label htmlFor={id}>{words[leg]}</label>
                {/* Text, like the distance: the server says what it makes of it. */}
                <input
                  id={id}
                  className={styles.input}
                  type="text"
                  inputMode="decimal"
                  autoComplete="off"
                  value={draft[field]}
                  aria-describedby={legHintId}
                  onChange={(event) => onType({ [field]: event.target.value })}
                />
              </div>
            )
          })}
          <p id={legHintId} className={`${styles.hint} ${styles.whole}`}>
            {hints.leg}
          </p>
        </>
      )}
      {!triathlon && (
        <div className={styles.field}>
          <label htmlFor={distanceId}>{words.distance}</label>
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
            {hints.distance}
          </p>
        </div>
      )}
      <div className={styles.field}>
        <label htmlFor={durationId}>{parts.duration}</label>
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
          {triathlon ? words.triathlonDurationHint : words.durationHint}
        </p>
      </div>
      <fieldset
        className={`${styles.priorities} ${styles.whole}`}
        aria-describedby={priorityHintId}
      >
        <legend>{parts.priority}</legend>
        <div className={styles.choices}>
          {PRIORITIES.map((priority) => (
            <label key={priority} className={styles.choice}>
              <input
                type="radio"
                name={priorityName}
                value={priority}
                checked={draft.priority === priority}
                // Choosing B starts its lighter days at the server's default.
                onChange={() =>
                  onType(
                    priority === 'B' && draft.priority !== 'B'
                      ? { priority, lightDays: lightDays.default }
                      : { priority },
                  )
                }
              />
              {priority}
            </label>
          ))}
        </div>
        <p id={priorityHintId} className={styles.hint}>
          {words.priorityHint}
        </p>
      </fieldset>
      {draft.priority === 'B' && (
        <fieldset
          className={`${styles.priorities} ${styles.whole}`}
          aria-describedby={lightDaysHintId}
        >
          <legend>{words.lighterDays}</legend>
          <div className={styles.choices}>
            {lightDayChoices.map((days) => (
              <label key={days} className={styles.choice}>
                <input
                  type="radio"
                  name={lightDaysName}
                  value={days}
                  checked={draft.lightDays === days}
                  onChange={() => onType({ lightDays: days })}
                />
                {days}
              </label>
            ))}
          </div>
          <p id={lightDaysHintId} className={styles.hint}>
            {words.lighterDaysHint}
          </p>
        </fieldset>
      )}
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
