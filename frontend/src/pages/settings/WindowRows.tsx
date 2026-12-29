import { useId, useRef } from 'react'
import type { WindowSport } from '../../api/types'
import { useWords } from '../../words/useLanguage'
import { planSportWords } from '../planning/planWords'
import styles from './settings.module.css'
import { windowRowsWords } from './windowRowsWords'
import { newWindow, WINDOW_SPORTS, type WindowDraft } from './windows'

/**
 * The windows of one day, being edited: a row for each, with its start, its
 * end and its sports, a way to remove it, and a way to add one.
 *
 * It knows nothing of the week: `name` says whose windows they are ("Monday",
 * or a day of the calendar), as it stands inside a line, so that each field
 * can be told from the same field of another row by its name. It checks
 * nothing either: the server does.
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
  const words = useWords(windowRowsWords)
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
          number={index + 1}
          name={name}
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
        {words.add(name)}
      </button>
    </>
  )
}

function WindowRow({
  window,
  number,
  name,
  disabled,
  onChange,
  onRemove,
}: {
  window: WindowDraft
  /** Which window of the day it is, counted from 1. */
  number: number
  name: string
  disabled: boolean
  onChange: (changes: Partial<WindowDraft>) => void
  onRemove: () => void
}) {
  const words = useWords(windowRowsWords)
  const sports = useWords(planSportWords)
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
        <label htmlFor={startId}>{words.start(number, name)}</label>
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
        <label htmlFor={endId}>{words.end(number, name)}</label>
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
            {words.sport(sports[sport], number, name)}
          </label>
        ))}
        <button
          type="button"
          className={`${styles.quiet} ${styles.removeWindow}`}
          disabled={disabled}
          onClick={onRemove}
        >
          {words.remove(number, name)}
        </button>
      </div>
    </div>
  )
}
