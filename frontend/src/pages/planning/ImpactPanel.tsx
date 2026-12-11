import { type ReactNode, useEffect, useId, useRef } from 'react'
import { explain } from '../../api/explain'
import type { ThresholdKind } from '../../api/thresholds'
import type {
  CommandSent,
  EditedSession,
  PlanSession,
  PreviewSide,
  SessionSnapshot,
  ThresholdsApplied,
} from '../../api/types'
import {
  formatDuration,
  formatHours,
  formatNumber,
  formatShare,
  formatWeekdayAndDay,
} from '../../format'
import { Intensity } from '../calendar/Intensity'
import {
  SPOKEN,
  SPORT_NAMES as THRESHOLD_SPORTS,
  written,
} from '../settings/thresholdWords'
import styles from './planning.module.css'
import { ViolationList } from './violations'
import { useEditor } from './weekEditor'
import { sessionMarks, SPORT_NAMES } from './words'

/**
 * What a change previewed does to the week, shown in place under it (spec
 * 12.2, 4.2; step 12 of stage 3): the sessions it touches, the week's figures
 * now and after, its time in the zones, and the rules broken. It shows the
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
 */
export function ImpactPanel() {
  const editor = useEditor()
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const answer = editor?.shown?.answer
  useEffect(() => {
    if (answer !== undefined) heading.current?.focus()
  }, [answer])

  if (editor === null || editor.shown === null || answer === undefined) {
    return null
  }
  const { before, after } = answer
  const { pressed, failed } = editor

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
      <div className={styles.impactPart}>
        <ViolationList
          heading="Rules broken after the change"
          level={4}
          violations={after.violations}
          marksNew
        />
        {before.violations.length > 0 && (
          <ViolationList
            heading="Rules broken now"
            level={4}
            violations={before.violations}
          />
        )}
        <p className={styles.says}>
          A broken rule is a warning. You can apply the change anyway.
        </p>
      </div>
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
    </section>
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

interface Sides {
  before: PreviewSide
  after: PreviewSide
}

/** One part of the panel, under its own heading. */
function Part({ name, children }: { name: string; children: ReactNode }) {
  const id = useId()
  return (
    <div role="group" aria-labelledby={id} className={styles.impactPart}>
      <h4 id={id} className={styles.warningsHeading}>
        {name}
      </h4>
      {children}
    </div>
  )
}

/** The sessions the change touches on each side, as the server marks them. */
function Sessions({ before, after }: Sides) {
  return (
    <Part name="Sessions">
      <div className={styles.impactSides}>
        <SessionsOf name="Now" sessions={before.sessions} />
        <SessionsOf name="After" sessions={after.sessions} />
      </div>
    </Part>
  )
}

function SessionsOf({
  name,
  sessions,
}: {
  name: string
  sessions: EditedSession[]
}) {
  const id = useId()
  const touched = sessions.filter((one) => one.changed)
  return (
    <div className={styles.impactSide}>
      <p id={id} className={styles.impactSideName}>
        {name}
      </p>
      {touched.length === 0 ? (
        <p className={styles.says}>None.</p>
      ) : (
        <ul aria-labelledby={id} className={styles.sessions}>
          {touched.map((one, index) => (
            <SessionLine key={`${index} ${one.id}`} session={one} />
          ))}
        </ul>
      )}
    </div>
  )
}

/**
 * A session as a week's line shows it: day and start, name, length, load and
 * its marks. The History writes a session of a change the same way (step 13
 * of stage 3).
 */
export function SessionLine({
  session,
}: {
  session: Pick<
    PlanSession,
    | 'key'
    | 'skipped'
    | 'title'
    | 'day'
    | 'start'
    | 'seconds'
    | 'load'
    | 'origin'
    | 'locked'
    | 'warned'
    | 'edited_outside'
    | 'written'
  >
}) {
  const marks = sessionMarks(session)
  return (
    <li className={session.key ? styles.keySession : styles.session}>
      <p className={styles.sessionTitle}>
        {session.skipped ? <s>{session.title}</s> : session.title}
      </p>
      {marks.length > 0 && (
        <p className={styles.marks}>
          {marks.map((mark) => (
            <span key={mark} className={styles.mark}>
              {mark}
            </span>
          ))}
        </p>
      )}
      <p className={styles.sessionNumbers}>
        <span>{formatWeekdayAndDay(session.day)}</span>
        <span>{session.start}</span>
        <span>{formatDuration(session.seconds)}</span>
        <span>Load {formatNumber(session.load)}</span>
      </p>
    </li>
  )
}

/**
 * The week's figures now and after, one row each, as the week writes them. A
 * sport's row is there only in a week of two sports or more, as the week's
 * own sums by sport (a ruling of step 10 of stage 3).
 */
function Figures({ before, after }: Sides) {
  const rows: { name: string; now: string; then: string }[] = [
    {
      name: 'Load',
      now: formatNumber(before.load),
      then: formatNumber(after.load),
    },
    {
      name: 'Time',
      now: formatHours(before.seconds),
      then: formatHours(after.seconds),
    },
  ]
  if (before.by_sport.length >= 2) {
    for (const one of before.by_sport) {
      const later = after.by_sport.find((each) => each.sport === one.sport)
      rows.push({
        name: SPORT_NAMES[one.sport],
        now: `${formatHours(one.seconds)}, ${formatShare(one.share)} of the time`,
        then:
          later === undefined
            ? '–'
            : `${formatHours(later.seconds)}, ${formatShare(later.share)} of the time`,
      })
    }
  }
  rows.push(
    {
      name: 'Fitness on Sunday',
      now: formatNumber(before.fitness),
      then: formatNumber(after.fitness),
    },
    {
      name: 'Fatigue on Sunday',
      now: formatNumber(before.fatigue),
      then: formatNumber(after.fatigue),
    },
    {
      name: 'Form on Sunday',
      now: formatNumber(before.form),
      then: formatNumber(after.form),
    },
  )
  return (
    <table className={styles.impactTable}>
      <caption>The week now and after the change</caption>
      <thead>
        <tr>
          <td />
          <th scope="col">Now</th>
          <th scope="col">After</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((one) => (
          <tr key={one.name}>
            <th scope="row">{one.name}</th>
            <td>{one.now}</td>
            <td>{one.then}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** Each side's planned time in the zones, as the Calendar's week shows a planned week's. */
function Zones({ before, after }: Sides) {
  return (
    <Part name="Time in the zones">
      <div className={styles.impactSides}>
        {[
          { name: 'Now', side: before },
          { name: 'After', side: after },
        ].map(({ name, side }) =>
          side.intensity === null ? (
            <div key={name} className={styles.impactSide}>
              <p className={styles.impactSideName}>{name}</p>
              <p className={styles.says}>No planned time.</p>
            </div>
          ) : (
            <div key={name} className={styles.impactSide}>
              <Intensity intensity={side.intensity} name={name} />
            </div>
          ),
        )}
      </div>
    </Part>
  )
}
