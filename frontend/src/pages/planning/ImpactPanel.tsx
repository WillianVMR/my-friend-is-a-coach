import { useEffect, useId, useRef } from 'react'
import { explain } from '../../api/explain'
import type { ThresholdKind } from '../../api/thresholds'
import type {
  CommandSent,
  SessionSnapshot,
  ThresholdsApplied,
} from '../../api/types'
import {
  SPOKEN,
  SPORT_NAMES as THRESHOLD_SPORTS,
  written,
} from '../settings/thresholdWords'
import { Figures, Rules, Sessions, Zones } from './impactParts'
import styles from './planning.module.css'
import { useEditor } from './weekEditor'

/**
 * What a change previewed does to the week, shown in place under it (spec
 * 12.2, 4.2; step 12 of stage 3): the sessions it touches, the week's figures
 * now and after, its time in the zones, and the rules broken, each a part of
 * `impactParts`, which the coach's panel shows too. It shows the
 * preview's two sides as the server answered them and computes and compares
 * nothing (a ruling approved with the plan): which sessions are touched is
 * the server's `changed`, which rules are new its `new`. A broken rule warns
 * and never blocks (decided in step 11 of stage 3).
 *
 * Its heading takes the focus when a preview answers. Apply sends the
 * commands with the preview's token; Cancel closes it.
 *
 * A week made again and thresholds applied each have a heading of their own,
 * which names what is previewed, and the preview of an apply says the
 * thresholds before and after, as the server answers them (step 14 of stage
 * 3, R14, a ruling approved with the plan).
 *
 * A change the rules propose for the week under way is shown by its own
 * panel (`AdaptPanel`), which holds the same parts and the same buttons.
 */
export function ImpactPanel() {
  const editor = useEditor()
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const answer = editor?.shown?.answer
  useEffect(() => {
    if (answer !== undefined) heading.current?.focus()
  }, [answer])

  if (
    editor === null ||
    editor.shown === null ||
    answer === undefined ||
    editor.opened?.kind === 'adapt'
  ) {
    return null
  }
  const { before, after } = answer

  return (
    <section aria-labelledby={headingId} className={styles.impact}>
      <h3
        ref={heading}
        id={headingId}
        className={styles.impactHeading}
        tabIndex={-1}
      >
        {headingOf(editor.shown.commands)}
      </h3>
      {answer.thresholds !== null && (
        <Thresholds thresholds={answer.thresholds} />
      )}
      <Sessions before={before} after={after} />
      <Figures before={before} after={after} />
      <Zones before={before} after={after} />
      <Rules before={before} after={after} />
      <ApplyOrCancel />
    </section>
  )
}

/**
 * Apply and Cancel under a change previewed, and what went wrong with its
 * apply or its Preview again, the server's sentence, with Preview again where
 * it helps.
 */
export function ApplyOrCancel() {
  const editor = useEditor()
  if (editor === null) return null
  const { pressed, failed } = editor
  return (
    <>
      <div className={styles.questionButtons}>
        <button
          type="button"
          className="button"
          disabled={pressed !== null}
          onClick={editor.apply}
        >
          {pressed === 'apply' ? 'Applying…' : 'Apply'}
        </button>
        <button
          type="button"
          className={styles.quiet}
          disabled={pressed !== null}
          onClick={editor.cancel}
        >
          Cancel
        </button>
      </div>
      {failed !== null && (
        <div className={styles.impactFailed}>
          <p role="alert" className={styles.failure}>
            {explain(failed.error)}
          </p>
          {failed.again && (
            <button
              type="button"
              className="button"
              disabled={pressed !== null}
              onClick={(event) => editor.previewAgain(event.currentTarget)}
            >
              {pressed === 'again' ? 'Previewing…' : 'Preview again'}
            </button>
          )}
        </div>
      )}
    </>
  )
}

/**
 * The panel's heading: its own for a week made again and for thresholds
 * applied, which each go alone in their list; "What this changes" for any
 * other change.
 */
function headingOf(commands: CommandSent[]): string {
  const [first] = commands
  if (commands.length === 1 && first?.type === 'regenerate_week') {
    return 'Make this week again'
  }
  if (commands.length === 1 && first?.type === 'apply_threshold') {
    return 'Apply the thresholds in force'
  }
  return 'What this changes'
}

/**
 * The thresholds of a plan's snapshot, each with the sport and the kind of
 * threshold it is, so that it is named and written in the words of Settings:
 * the FTP and the LTHR are the bike's, the threshold pace the run's, the CSS
 * the swim's, and `run_lthr` the run's LTHR, held only for a plan whose file
 * reads it.
 */
const SNAPSHOT_THRESHOLDS = [
  { field: 'ftp', sport: 'bike', kind: 'ftp' },
  { field: 'lthr', sport: 'bike', kind: 'lthr' },
  { field: 'threshold_pace', sport: 'run', kind: 'threshold_pace' },
  { field: 'css', sport: 'swim', kind: 'css' },
  { field: 'run_lthr', sport: 'run', kind: 'lthr' },
] as const satisfies readonly {
  field: keyof SessionSnapshot
  sport: keyof typeof THRESHOLD_SPORTS
  kind: ThresholdKind
}[]

/**
 * The thresholds an apply sets the week from and to, one line a threshold
 * either side holds, each value as the server gave it: a line whose two
 * values are the same is shown as well, and nothing is compared.
 */
function Thresholds({ thresholds }: { thresholds: ThresholdsApplied }) {
  const { before, after } = thresholds
  const rows = SNAPSHOT_THRESHOLDS.filter(
    ({ field }) => before[field] !== null || after[field] !== null,
  )
  const value = (kind: ThresholdKind, held: number | null) =>
    held === null ? '–' : written(kind, held)
  return (
    <table className={styles.impactTable}>
      <caption>The thresholds now and after the change</caption>
      <thead>
        <tr>
          <td />
          <th scope="col">Now</th>
          <th scope="col">After</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(({ field, sport, kind }) => (
          <tr key={field}>
            <th scope="row">{`${THRESHOLD_SPORTS[sport]} ${SPOKEN[kind]}`}</th>
            <td>{value(kind, before[field])}</td>
            <td>{value(kind, after[field])}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
