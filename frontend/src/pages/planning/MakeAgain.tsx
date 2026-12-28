import { explain } from '../../api/explain'
import { useWords } from '../../words/useLanguage'
import { changeWords } from './changeWords'
import { editorWords } from './editorWords'
import styles from './planning.module.css'
import { useEditor } from './weekEditor'

/**
 * "Make again" under a generated week (spec 4.2, 12.1; step 14 of stage 3):
 * the week made again around what is kept, as one change of the week like
 * any other, previewed, in the History and undoable (decided by the athlete
 * on 2026-12-09, step 14 of stage 3).
 *
 * It stands where the options say the week takes it (`regenerates`) and
 * nowhere else (R15, a ruling approved with the plan): a week that would
 * come out as it is offers none, and the screen decides nothing by a date, a
 * lock or a status. Pressed, it previews the one command at once, with no
 * question first, the impact panel being the confirmation; a refusal is the
 * server's sentence, said under the row.
 */
export function MakeAgain() {
  const editor = useEditor()
  const words = useWords(editorWords)
  const { previewing } = useWords(changeWords)
  const options = editor?.options
  if (editor === null || options == null || !options.regenerates) return null
  const isThis = editor.opened?.kind === 'regenerate'
  // One action at a time: while a change is previewed or a request is out,
  // the button waits, and says why.
  const waits = editor.oneAtATime

  return (
    <>
      <button
        id={editor.regenerateButtonId}
        type="button"
        className={styles.quiet}
        aria-describedby={waits ? editor.waitsId : undefined}
        disabled={waits}
        onClick={(event) => editor.regenerate(event.currentTarget)}
      >
        {isThis && editor.pressed === 'regenerate'
          ? previewing
          : words.makeAgain}
      </button>
      {isThis && editor.refused !== null && (
        <p role="alert" className={styles.failure}>
          {explain(editor.refused)}
        </p>
      )}
    </>
  )
}
