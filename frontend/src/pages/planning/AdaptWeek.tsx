import { useEffect, useId, useRef } from 'react'
import { explain } from '../../api/explain'
import type { WeekAdaptation, WeekFound } from '../../api/types'
import { useWords } from '../../words/useLanguage'
import { ReadinessLine } from '../calendar/Readiness'
import { adaptWords } from './adaptWords'
import { changeWords } from './changeWords'
import { ApplyOrCancel } from './ImpactPanel'
import { Figures, Rules, Sessions, Zones } from './impactParts'
import styles from './planning.module.css'
import { useEditor } from './weekEditor'
import { weekWords } from './weekWords'

/**
 * "Adapt the rest of this week" under the week under way (spec 13.2, 4.2;
 * step 8 of stage 4). No job changes a week under way (decided on
 * 2026-12-15): the athlete presses, sees one change in the editor's preview,
 * and applies it or not.
 *
 * It stands where the options say the week takes it (`adapts`) and nowhere
 * else: the screen decides nothing by a date. Pressed, it asks the server at
 * once, with no question first, and what the server answers opens under the
 * row, as one of the editor's kinds, one action at a time (`AdaptPanel`). A
 * refusal is the server's sentence, said under the row, as "Make again" says
 * its own.
 */
export function AdaptWeek() {
  const editor = useEditor()
  const { adapt } = useWords(adaptWords)
  const { previewing } = useWords(changeWords)
  const options = editor?.options
  if (editor === null || options == null || !options.adapts) return null
  const isThis = editor.opened?.kind === 'adapt'
  // One action at a time: while a change is previewed or a request is out,
  // the button waits, and says why.
  const waits = editor.oneAtATime

  return (
    <>
      <button
        id={editor.adaptButtonId}
        type="button"
        className={styles.quiet}
        aria-describedby={waits ? editor.waitsId : undefined}
        disabled={waits}
        onClick={(event) => editor.adapt(event.currentTarget)}
      >
        {isThis && editor.pressed === 'adapt' ? previewing : adapt}
      </button>
      {isThis && editor.refused !== null && (
        <p role="alert" className={styles.failure}>
          {explain(editor.refused)}
        </p>
      )}
    </>
  )
}

/**
 * What adapting the week under way answered, where the editor's preview
 * opens, under its own heading, which takes the focus: what the rules found,
 * each with the server's sentence; readiness with its label when a rule of
 * readiness speaks (R16); then the one change proposed, its reason and the
 * editor's own parts of its preview, with what is left for another press and
 * Apply and Cancel; or, with no change proposed, the server's sentence and
 * Close, and nothing to apply.
 *
 * Every sentence is the server's; the screen words none of the rules' and
 * judges nothing. Apply sends the preview's token to the adaptation's route,
 * and the week is read again as after any change.
 */
export function AdaptPanel() {
  const editor = useEditor()
  const { adapt } = useWords(adaptWords)
  const { close } = useWords(changeWords)
  const week = useWords(weekWords)
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const adapted = editor?.adapted ?? null
  useEffect(() => {
    if (adapted !== null) heading.current?.focus()
  }, [adapted])

  if (editor === null || adapted === null) return null
  const { proposal } = adapted
  const shown = editor.shown

  return (
    <section aria-labelledby={headingId} className={styles.impact}>
      <h3
        ref={heading}
        id={headingId}
        className={styles.impactHeading}
        tabIndex={-1}
      >
        {adapt}
      </h3>
      {fromReadiness(adapted) && (
        <ReadinessLine readiness={adapted.readiness} />
      )}
      {adapted.found.length > 0 && <Found found={adapted.found} />}
      {proposal !== null && shown !== null ? (
        <>
          <p className={styles.says}>
            <span className={styles.briefSetName}>
              {week.briefLine(week.why)}
            </span>{' '}
            {proposal.sentence}
          </p>
          <Sessions before={shown.answer.before} after={shown.answer.after} />
          <Figures before={shown.answer.before} after={shown.answer.after} />
          <Zones before={shown.answer.before} after={shown.answer.after} />
          <Rules before={shown.answer.before} after={shown.answer.after} />
          {adapted.again !== null && (
            <p className={styles.says}>{adapted.again}</p>
          )}
          <ApplyOrCancel />
        </>
      ) : (
        <>
          {adapted.nothing !== null && (
            <p className={styles.says}>{adapted.nothing}</p>
          )}
          <div className={styles.questionButtons}>
            <button
              type="button"
              className={styles.quiet}
              disabled={editor.pressed !== null}
              onClick={editor.cancel}
            >
              {close}
            </button>
          </div>
        </>
      )}
    </section>
  )
}

/**
 * Readiness is said when a rule of readiness speaks: the change proposed is
 * its, or it found something. Its label goes with it (R16).
 */
const fromReadiness = (adapted: WeekAdaptation) =>
  adapted.proposal?.rule === 'red_readiness' ||
  adapted.found.some((one) => one.rule === 'red_readiness')

/**
 * What the rules found, in the server's order: the session spoken of, by its
 * day and title, when there is one, then the server's sentence.
 */
function Found({ found }: { found: WeekFound[] }) {
  const id = useId()
  const words = useWords(adaptWords)
  return (
    <div role="group" aria-labelledby={id} className={styles.impactPart}>
      <h4 id={id} className={styles.warningsHeading}>
        {words.whatWasFound}
      </h4>
      <ul className={styles.adaptFound}>
        {found.map((one, index) => (
          <li key={`${index} ${one.case} ${one.session ?? ''}`}>
            {one.day !== null && one.title !== null && (
              <span className={styles.adaptFoundSession}>
                {words.ofSession(one.day, one.title)}{' '}
              </span>
            )}
            {one.sentence}
          </li>
        ))}
      </ul>
    </div>
  )
}
