import { useId, type FormEvent, type ReactNode } from 'react'
import { explain } from '../../api/explain'
import type { CommandSent, EditDay, EditTemplate } from '../../api/types'
import { formatDuration, formatWeekdayAndDay } from '../../format'
import { windowInWords } from '../settings/windows'
import styles from './planning.module.css'
import { useEditor } from './weekEditor'
import { levelName, SPORT_NAMES } from './words'

/**
 * The fields of the forms that change a generated week on Planning (step 12
 * of stage 3), shared by a session's actions and a session added. Each offers
 * only what the server's options list and checks nothing: a select starts on
 * a choice of nothing, and Preview waits while a field shown is empty.
 */

/** One field: its label above it. */
function Field({
  id,
  label,
  wide = false,
  children,
}: {
  id: string
  label: string
  /** Room for a long name, such as a template's. */
  wide?: boolean
  children: ReactNode
}) {
  return (
    <div
      className={
        wide ? `${styles.briefField} ${styles.editWide}` : styles.briefField
      }
    >
      <label htmlFor={id}>{label}</label>
      {children}
    </div>
  )
}

/** A select of what the server listed, with a first choice of nothing. */
function Choice({
  label,
  none,
  value,
  choices,
  onChange,
  describedBy,
  wide = false,
}: {
  label: string
  none: string
  value: string
  choices: { value: string; name: string }[]
  onChange: (value: string) => void
  describedBy?: string
  wide?: boolean
}) {
  const id = useId()
  return (
    <Field id={id} label={label} wide={wide}>
      <select
        id={id}
        className={styles.briefInput}
        value={value}
        aria-describedby={describedBy}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">{none}</option>
        {choices.map((one) => (
          <option key={one.value} value={one.value}>
            {one.name}
          </option>
        ))}
      </select>
    </Field>
  )
}

/**
 * The days the options list as open, in words. The sentence of the chosen
 * day's windows, which `StartField` says under the start with the id
 * `windowsId`, describes the day too, so a screen reader hears it on both.
 */
export function DayField({
  days,
  value,
  onChange,
  windowsId,
}: {
  days: EditDay[]
  value: string
  onChange: (day: string) => void
  windowsId: string
}) {
  const said = days.some((one) => one.date === value)
  return (
    <Choice
      label="Day"
      none="Choose a day"
      value={value}
      choices={days
        .filter((one) => one.open)
        .map((one) => ({
          value: one.date,
          name: formatWeekdayAndDay(one.date),
        }))}
      onChange={onChange}
      describedBy={said ? windowsId : undefined}
    />
  )
}

/**
 * A start, typed as a window's start is on Settings, and beside it the
 * windows of the day chosen as the server stores them now. They inform; the
 * form refuses nothing.
 */
export function StartField({
  days,
  day,
  value,
  onChange,
  windowsId,
}: {
  days: EditDay[]
  day: string
  value: string
  onChange: (start: string) => void
  /** The id of the sentence of the day's windows, which the Day refers to too. */
  windowsId: string
}) {
  const id = useId()
  const chosen = days.find((one) => one.date === day)
  return (
    <Field id={id} label="Start">
      <input
        id={id}
        className={styles.briefInput}
        type="time"
        value={value}
        aria-describedby={chosen === undefined ? undefined : windowsId}
        onChange={(event) => onChange(event.target.value)}
      />
      {chosen !== undefined && (
        <p id={windowsId} className={styles.briefHint}>
          {chosen.windows.length === 0
            ? 'No window that day.'
            : `Windows that day: ${chosen.windows.map(windowInWords).join('; ')}.`}
        </p>
      )}
    </Field>
  )
}

/** A template the options list, named with its sport: "Short intervals, bike". */
const templateName = (template: EditTemplate) =>
  `${template.name}, ${SPORT_NAMES[template.sport].toLowerCase()}`

export function TemplateField({
  templates,
  value,
  onChange,
  describedBy,
}: {
  templates: EditTemplate[]
  value: string
  onChange: (template: string) => void
  describedBy?: string
}) {
  return (
    <Choice
      label="Template"
      none="Choose a template"
      value={value}
      choices={templates.map((one) => ({
        value: one.id,
        name: templateName(one),
      }))}
      onChange={onChange}
      describedBy={describedBy}
      wide
    />
  )
}

/** The levels of a template, by how many it has, each sent as its index from 0. */
export function LevelField({
  levels,
  value,
  onChange,
}: {
  levels: number
  value: string
  onChange: (level: string) => void
}) {
  return (
    <Choice
      label="Level"
      none="Choose a level"
      value={value}
      choices={Array.from({ length: levels }, (_, index) => ({
        value: String(index),
        name: levelName(index),
      }))}
      onChange={onChange}
    />
  )
}

/** The lengths the options list, as the screen writes a duration. */
export function LengthField({
  lengths,
  value,
  onChange,
}: {
  lengths: number[]
  value: string
  onChange: (seconds: string) => void
}) {
  return (
    <Choice
      label="Length"
      none="Choose a length"
      value={value}
      choices={lengths.map((seconds) => ({
        value: String(seconds),
        name: formatDuration(seconds),
      }))}
      onChange={onChange}
    />
  )
}

/** A choice among the week's other sessions, each named as its line names it. */
export function SessionField({
  sessions,
  value,
  onChange,
}: {
  sessions: { value: string; name: string }[]
  value: string
  onChange: (session: string) => void
}) {
  return (
    <Choice
      label="Swap with"
      none="Choose a session"
      value={value}
      choices={sessions}
      onChange={onChange}
    />
  )
}

/**
 * A form that ends in Preview: held while `command` is null, a field shown
 * being empty, and saying "Previewing…" while its request is out. A preview
 * the server refuses is said in the form, by `explain`, and the form stays as
 * typed.
 */
export function PreviewForm({
  label,
  command,
  children,
}: {
  label: string
  command: CommandSent | null
  children: ReactNode
}) {
  const editor = useEditor()
  if (editor === null) return null
  const sending = editor.pressed === 'preview'
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const button = event.currentTarget.querySelector<HTMLButtonElement>(
      'button[type="submit"]',
    )
    if (command !== null && button !== null) {
      editor.preview([command], button, 'preview')
    }
  }
  return (
    <form aria-label={label} className={styles.editForm} onSubmit={submit}>
      <div className={styles.editRow}>{children}</div>
      <button
        type="submit"
        className={`button ${styles.editPreview}`}
        disabled={command === null || editor.pressed !== null}
      >
        {sending ? 'Previewing…' : 'Preview'}
      </button>
      <Refusal />
    </form>
  )
}

/** The server's refusal of the last preview, in its sentence. */
export function Refusal() {
  const editor = useEditor()
  if (editor === null || editor.refused === null) return null
  return (
    <p role="alert" className={styles.failure}>
      {explain(editor.refused)}
    </p>
  )
}
