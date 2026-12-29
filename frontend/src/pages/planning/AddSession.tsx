import { useId } from 'react'
import { useWords } from '../../words/useLanguage'
import { changeWords } from './changeWords'
import {
  addCommand,
  asksLength,
  asksLevel,
  type EditDraft,
  templateOf,
} from './editDraft'
import {
  DayField,
  LengthField,
  LevelField,
  PreviewForm,
  StartField,
  TemplateField,
} from './editFields'
import { editorWords } from './editorWords'
import styles from './planning.module.css'
import { useEditor } from './weekEditor'

/**
 * "Add a session" under a week that takes one (the server's `adds`), and its
 * form once pressed: a day, a start and a template, then a level for a
 * template with levels or a length for an easy one, from the template's own
 * lengths, and neither for the benchmark ride (step 12 of stage 3). Nothing is offered that the options do not
 * list.
 */
export function AddSession() {
  const editor = useEditor()
  const windowsId = useId()
  const words = useWords(editorWords)
  const shared = useWords(changeWords)
  const options = editor?.options
  if (editor === null || options == null || !options.adds) return null
  const isOpen = editor.opened?.kind === 'add'
  const waits = editor.pressed !== null || (editor.oneAtATime && !isOpen)
  const { draft } = editor
  const set = (changes: Partial<EditDraft>) =>
    editor.setDraft({ ...draft, ...changes })
  const template = templateOf(options.templates, draft)

  return (
    <>
      <button
        id={editor.addButtonId}
        type="button"
        className={styles.quiet}
        aria-expanded={isOpen}
        aria-describedby={waits ? editor.waitsId : undefined}
        disabled={waits}
        onClick={editor.toggleAdd}
      >
        {words.addSession}
      </button>
      {isOpen && (
        <div className={styles.actions}>
          <PreviewForm
            label={words.addSession}
            command={addCommand(draft, options.templates)}
          >
            <DayField
              days={options.days}
              value={draft.day}
              onChange={(day) => set({ day })}
              windowsId={windowsId}
            />
            <StartField
              days={options.days}
              day={draft.day}
              windowsId={windowsId}
              value={draft.start}
              onChange={(start) => set({ start })}
            />
            <TemplateField
              templates={options.templates}
              value={draft.template}
              // Another template's levels and lengths are its own.
              onChange={(chosen) =>
                set({ template: chosen, level: '', seconds: '' })
              }
            />
            {asksLevel(template) && template?.levels != null && (
              <LevelField
                levels={template.levels}
                value={draft.level}
                onChange={(level) => set({ level })}
              />
            )}
            {asksLength(template) && template?.lengths != null && (
              <LengthField
                lengths={template.lengths}
                value={draft.seconds}
                onChange={(seconds) => set({ seconds })}
              />
            )}
          </PreviewForm>
          <button
            type="button"
            className={styles.quiet}
            disabled={editor.pressed !== null}
            onClick={editor.close}
          >
            {shared.close}
          </button>
        </div>
      )}
    </>
  )
}
