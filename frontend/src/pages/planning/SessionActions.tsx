import { useId } from 'react'
import type {
  EditSessionOptions,
  PlanSession,
  SessionCommand,
} from '../../api/types'
import { useWords } from '../../words/useLanguage'
import { changeWords } from './changeWords'
import {
  type EditDraft,
  asksLevel,
  isFixed,
  sessionCommand,
  sessionNameNow,
  templateOf,
  WITHOUT_FORM,
} from './editDraft'
import {
  DayField,
  LengthField,
  LevelField,
  PreviewForm,
  Refusal,
  SessionField,
  StartField,
  TemplateField,
} from './editFields'
import { actionFormWords, actionWords, editorWords } from './editorWords'
import styles from './planning.module.css'
import { type Editor, useEditor } from './weekEditor'

/**
 * A session's "Change" and, under its line once pressed, the actions it takes
 * now, as buttons in the order the server lists them (step 12 of stage 3).
 * Nothing is offered that the options do not list: a session that takes
 * nothing has no "Change".
 */

/**
 * What a session the coach wrote says in place of Resize and Change level,
 * which have no template to scale from (step C4 of the coach). The server's
 * options leave both out for it; the screen says why from the session's own
 * `written`, and offers nothing the options do not list. The English of it:
 * the screen reads `editorWords`.
 */
export const ASK_THE_COACH = editorWords.en.askTheCoach

/** What the options say the session takes, or nothing outside an editor or a week that takes no edit. */
function optionsOf(editor: Editor | null, session: PlanSession) {
  return editor?.options?.sessions.find((one) => one.id === session.id)
}

export function ChangeButton({ session }: { session: PlanSession }) {
  const editor = useEditor()
  const words = useWords(editorWords)
  const options = optionsOf(editor, session)
  if (editor === null || options === undefined || options.takes.length === 0) {
    return null
  }
  const isOpen =
    editor.opened?.kind === 'session' && editor.opened.id === session.id
  // One action at a time: while a change is previewed or a request is out,
  // the other sessions' "Change" waits, and says why.
  const waits = editor.pressed !== null || (editor.oneAtATime && !isOpen)
  return (
    <button
      id={editor.changeButtonId(session.id)}
      type="button"
      className={styles.quiet}
      aria-label={words.changeSession(sessionNameNow(session))}
      aria-expanded={isOpen}
      aria-describedby={waits ? editor.waitsId : undefined}
      disabled={waits}
      onClick={() => editor.toggleSession(session.id)}
    >
      {words.change}
    </button>
  )
}

export function SessionActions({ session }: { session: PlanSession }) {
  const editor = useEditor()
  const words = useWords(editorWords)
  const shared = useWords(changeWords)
  const names = useWords(actionWords)
  const options = optionsOf(editor, session)
  if (
    editor === null ||
    options === undefined ||
    editor.opened?.kind !== 'session' ||
    editor.opened.id !== session.id
  ) {
    return null
  }
  const { action } = editor
  return (
    <div
      role="group"
      aria-label={words.actionsFor(sessionNameNow(session))}
      className={styles.actions}
    >
      <div className={styles.actionButtons}>
        {options.takes.map((one) => (
          <button
            key={one}
            type="button"
            className={styles.action}
            aria-pressed={
              WITHOUT_FORM.includes(one) ? undefined : action === one
            }
            disabled={editor.pressed !== null}
            onClick={(event) =>
              editor.choose(one, session, event.currentTarget)
            }
          >
            {editor.pressed === one ? shared.previewing : names[one]}
          </button>
        ))}
      </div>
      {session.written &&
        !options.takes.includes('resize_session') &&
        !options.takes.includes('change_level') && (
          <p className={styles.says}>{words.askTheCoach}</p>
        )}
      {action !== null && WITHOUT_FORM.includes(action) && <Refusal />}
      {action !== null && !WITHOUT_FORM.includes(action) && (
        <ActionForm
          action={action}
          session={session}
          options={options}
          editor={editor}
        />
      )}
      <button
        type="button"
        className={styles.quiet}
        disabled={editor.pressed !== null}
        onClick={editor.close}
      >
        {shared.close}
      </button>
    </div>
  )
}

/**
 * The form of an action that needs one. A replace keeps what the command
 * gives it: an easy template the session's own length, a key template the
 * length of its level (`ReplaceSession` in `app/editing/commands.py`), which
 * the help text says; the benchmark ride is always the same session, and the
 * help says that in its place.
 */
function ActionForm({
  action,
  session,
  options,
  editor,
}: {
  action: SessionCommand
  session: PlanSession
  options: EditSessionOptions
  editor: Editor
}) {
  const helpId = useId()
  const windowsId = useId()
  const words = useWords(editorWords)
  const forms = useWords(actionFormWords)
  const { draft } = editor
  const all = editor.options
  if (all === null) return null
  const set = (changes: Partial<EditDraft>) =>
    editor.setDraft({ ...draft, ...changes })
  const name = sessionNameNow(session)
  const command = sessionCommand(action, session.id, draft, all.templates)

  switch (action) {
    case 'move_session':
      return (
        <PreviewForm label={forms.move_session(name)} command={command}>
          <DayField
            days={all.days}
            value={draft.day}
            onChange={(day) => set({ day })}
            windowsId={windowsId}
          />
          <StartField
            days={all.days}
            day={draft.day}
            windowsId={windowsId}
            value={draft.start}
            onChange={(start) => set({ start })}
          />
        </PreviewForm>
      )
    case 'swap_sessions': {
      // The week's other sessions that take a swap, named as their lines are.
      const others = all.sessions
        .filter(
          (one) => one.id !== session.id && one.takes.includes('swap_sessions'),
        )
        .flatMap((one) => {
          const found = editor.week.sessions.find((each) => each.id === one.id)
          return found === undefined
            ? []
            : [{ value: found.id, name: sessionNameNow(found) }]
        })
      return (
        <PreviewForm label={forms.swap_sessions(name)} command={command}>
          <SessionField
            sessions={others}
            value={draft.other}
            onChange={(other) => set({ other })}
          />
        </PreviewForm>
      )
    }
    case 'replace_session': {
      const template = templateOf(all.templates, draft)
      return (
        <PreviewForm label={forms.replace_session(name)} command={command}>
          <TemplateField
            templates={all.templates}
            value={draft.template}
            // Another template's levels are its own.
            onChange={(chosen) => set({ template: chosen, level: '' })}
            describedBy={helpId}
          />
          {asksLevel(template) && template?.levels != null && (
            <LevelField
              levels={template.levels}
              value={draft.level}
              onChange={(level) => set({ level })}
            />
          )}
          <p id={helpId} className={styles.editHelp}>
            {isFixed(template) ? words.replaceHelpFixed : words.replaceHelp}
          </p>
        </PreviewForm>
      )
    }
    case 'resize_session':
      return (
        <PreviewForm label={forms.resize_session(name)} command={command}>
          <LengthField
            lengths={options.lengths ?? []}
            value={draft.seconds}
            onChange={(seconds) => set({ seconds })}
          />
        </PreviewForm>
      )
    case 'change_level':
      return (
        <PreviewForm label={forms.change_level(name)} command={command}>
          <LevelField
            levels={options.levels ?? 0}
            value={draft.level}
            onChange={(level) => set({ level })}
          />
        </PreviewForm>
      )
    default:
      return null
  }
}
