import { useId, useRef } from 'react'
import type { WindowSport } from '../../api/types'
import styles from './settings.module.css'
import { newWindow, WINDOW_SPORTS, type WindowDraft } from './windows'

const SPORT_NAMES: Record<WindowSport, string> = {
  bike: 'Bike',
  run: 'Run',
  swim: 'Swim',
}

/**
 * The windows of one day, being edited: a row for each, with its start, its
 * end and its sports, a way to remove it, and a way to add one.
 *
 * It knows nothing of the week: `name` says whose windows they are ("Monday",
 * or a day of the calendar), so that each field can be told from the same
 * field of another row by its name. It checks nothing either: the server does.
 */
export function WindowRows({
  name,
  windows,
  disabled,
  onChange,
}: {
  /** Whose windows these are, for the names a screen reader gives the fields. */
  name: string
  windows: WindowDraft[]
  disabled: boolean
  onChange: (windows: WindowDraft[]) => void
}) {
  const add = useRef<HTMLButtonElement>(null)

  const change = (key: number, changes: Partial<WindowDraft>) =>
    onChange(
      windows.map((one) => (one.key === key ? { ...one, ...changes } : one)),
    )

  const remove = (key: number) => {
    onChange(windows.filter((one) => one.key !== key))
    // The row and its button are gone: the focus goes where the day goes on.
    add.current?.focus()
  }

  return (
    <>
      {windows.map((one, index) => (
        <WindowRow
          key={one.key}
          window={one}
          // Which window of whose: "window 2, Monday".
          which={`window ${index + 1}, ${name}`}
          disabled={disabled}
          onChange={(changes) => change(one.key, changes)}
          onRemove={() => remove(one.key)}
        />
      ))}
      <button
        ref={add}
        type="button"
        className={`${styles.quiet} ${styles.addWindow}`}
        disabled={disabled}
        onClick={() => onChange([...windows, newWindow()])}
      >
        {/* The space stands outside the hidden part, or the name runs together. */}
        {'Add a window '}
        <span className={styles.unseen}>on {name}</span>
      </button>
    </>
  )
}

function WindowRow({
  window,
  which,
  disabled,
  onChange,
  onRemove,
}: {
  window: WindowDraft
  which: string
  disabled: boolean
  onChange: (changes: Partial<WindowDraft>) => void
  onRemove: () => void
}) {
  const startId = useId()
  const endId = useId()

  const tick = (sport: WindowSport, ticked: boolean) =>
    onChange({
      sports: ticked
        ? [...window.sports, sport]
        : window.sports.filter((one) => one !== sport),
    })

  return (
    <div className={styles.windowRow}>
      <div className={`${styles.field} ${styles.windowTime}`}>
        <label htmlFor={startId}>
          {'Start '}
          <span className={styles.unseen}>of {which}</span>
        </label>
        <input
          id={startId}
          className={`${styles.input} ${styles.timeInput}`}
          type="time"
          // A row just added is where the athlete goes on typing.
          autoFocus={window.added}
          value={window.start}
          onChange={(event) => onChange({ start: event.target.value })}
        />
      </div>
      <div className={`${styles.field} ${styles.windowTime}`}>
        <label htmlFor={endId}>
          {'End '}
          <span className={styles.unseen}>of {which}</span>
        </label>
        <input
          id={endId}
          className={`${styles.input} ${styles.timeInput}`}
          type="time"
          value={window.end}
          onChange={(event) => onChange({ end: event.target.value })}
        />
      </div>
      <div className={`${styles.choices} ${styles.windowChoices}`}>
        {WINDOW_SPORTS.map((sport) => (
          <label key={sport} className={`${styles.choice} ${styles.tick}`}>
            <input
              type="checkbox"
              checked={window.sports.includes(sport)}
              onChange={(event) => tick(sport, event.target.checked)}
            />
            {SPORT_NAMES[sport]}
            <span className={styles.unseen}>, {which}</span>
          </label>
        ))}
        <button
          type="button"
          className={`${styles.quiet} ${styles.removeWindow}`}
          disabled={disabled}
          onClick={onRemove}
        >
          {'Remove '}
          <span className={styles.unseen}>{which}</span>
        </button>
      </div>
    </div>
  )
}
