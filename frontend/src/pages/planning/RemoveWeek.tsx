import { useEffect, useId, useRef } from 'react'
import type { CommandSent } from '../../api/types'
import { formatDay } from '../../format'
import { Refusal } from './editFields'
import styles from './planning.module.css'
import { useEditor } from './weekEditor'

/**
 * "Remove this week" under a generated week, and the question it asks first
 * (step 12 of stage 3). The athlete asked on 2026-12-08 for a way to remove a
 * planned week when something in it was wrong, and decided what it removes
 * (decided by the athlete on 2026-12-08, step 12 of stage 3): every session
 * from today on, as one change, previewed and confirmed like any other;
 * sessions of days that have passed stay, and the question says so.
 *
 * Which sessions go is the server's: a delete for every session of the
 * options that takes one, in the options' order. The screen decides nothing
 * by a date, so the button is there when at least one session takes a
 * delete, and the sentence of the days that have passed is said when a
 * listed session does not take one. The preview, the impact panel and the
 * apply are those of any change.
 */
export function RemoveWeek() {
  const editor = useEditor()
  const options = editor?.options
  if (editor === null || options == null) return null
  const commands: CommandSent[] = options.sessions
    .filter((one) => one.takes.includes('delete_session'))
    .map((one) => ({ type: 'delete_session', session: one.id }))
  if (commands.length === 0) return null
  const isOpen = editor.opened?.kind === 'remove'
  // One action at a time: while another change is previewed or a request is
  // out, the button waits, and says why.
  const waits = editor.pressed !== null || (editor.oneAtATime && !isOpen)
  const passedStay = options.sessions.some(
    (one) => !one.takes.includes('delete_session'),
  )

  return (
    <>
      <button
        id={editor.removeButtonId}
        type="button"
        className={styles.quiet}
        aria-expanded={isOpen}
        aria-describedby={waits ? editor.waitsId : undefined}
        disabled={waits}
        onClick={editor.toggleRemove}
      >
        Remove this week
      </button>
      {isOpen && (
        <RemoveQuestion
          week={`the week of ${formatDay(editor.week.week_start)} to ${formatDay(editor.week.week_end)}`}
          passedStay={passedStay}
          sending={editor.pressed === 'remove'}
          waits={editor.pressed !== null}
          onPreview={(from) => editor.preview(commands, from, 'remove')}
          onKeep={editor.close}
        />
      )}
    </>
  )
}

/**
 * Whether to remove the week's sessions. It takes the keyboard when it
 * appears, so a keyboard is at the question and a screen reader says it, as
 * the question before a week is replaced does.
 */
function RemoveQuestion({
  week,
  passedStay,
  sending,
  waits,
  onPreview,
  onKeep,
}: {
  week: string
  /** A listed session takes no delete: the server keeps it. */
  passedStay: boolean
  sending: boolean
  waits: boolean
  onPreview: (from: HTMLElement) => void
  onKeep: () => void
}) {
  const questionId = useId()
  const howId = useId()
  const passedId = useId()
  const publishedId = useId()
  const group = useRef<HTMLDivElement>(null)
  useEffect(() => group.current?.focus(), [])

  return (
    <div
      ref={group}
      role="group"
      aria-labelledby={questionId}
      aria-describedby={
        passedStay
          ? `${howId} ${passedId} ${publishedId}`
          : `${howId} ${publishedId}`
      }
      tabIndex={-1}
      className={styles.question}
    >
      <p id={questionId}>Remove the sessions of {week}?</p>
      <p id={howId}>
        Every session from today on is deleted, as one change. You see what it
        changes before it is applied.
      </p>
      {passedStay && (
        <p id={passedId}>Sessions of days that have passed stay.</p>
      )}
      {/*
       * As when a week is replaced (decided by the athlete on 2026-12-04,
       * step 13 of stage 2): a deleted session's event is removed at the next
       * Publish. Always said: the screen does not look up what was published.
       */}
      <p id={publishedId}>
        If a session was published, its event is removed from Intervals.icu at
        the next Publish.
      </p>
      <div className={styles.questionButtons}>
        <button
          type="button"
          className="button"
          disabled={waits}
          onClick={(event) => onPreview(event.currentTarget)}
        >
          {sending ? 'Previewing…' : 'Preview the removal'}
        </button>
        <button
          type="button"
          className={styles.quiet}
          disabled={waits}
          onClick={onKeep}
        >
          Keep the week
        </button>
      </div>
      <Refusal />
    </div>
  )
}
