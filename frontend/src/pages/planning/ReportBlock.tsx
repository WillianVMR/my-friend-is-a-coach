import { useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { Link } from 'react-router'
import {
  askReportAgain,
  runAdaptation,
  useAdaptationPlanning,
} from '../../api/adaptation'
import { explain } from '../../api/explain'
import { ApiError } from '../../api/http'
import type {
  AdaptationPlanning,
  AdaptationReport,
  ReportChange,
  ReportSession,
  ReportUnplanned,
} from '../../api/types'
import { Pending } from '../../components/Pending'
import {
  formatDateTime,
  formatDay,
  formatDayOfWeek,
  formatDays,
  formatDuration,
  formatNumber,
  formatWatts,
  formatWeekdayAndDay,
} from '../../format'
import { ratioWords } from '../calendar/match'
import { ReadinessLine } from '../calendar/Readiness'
import { useWide } from '../calendar/useWide'
import { type SectionId } from '../settings/sections'
import { written } from '../settings/thresholdWords'
import styles from './planning.module.css'
import { SECTIONS, sectionName } from './sections'
import own from './report.module.css'
import {
  classWords,
  LOAD_UNJUDGED_WORDS,
  LOAD_VERDICT_WORDS,
  levelsInWords,
} from './reportWords'
import { SESSION_SPORTS } from './words'

type Writing =
  { phase: 'idle' } | { phase: 'sending' } | { phase: 'failed'; error: unknown }

/**
 * The weekly report on Planning, directly above Generate (spec 13.3, stage 4 step 7):
 * the week judged, its load against its target with the server's verdict,
 * each planned session with its class and the activity that carried it out,
 * the activities nothing planned, the changes for the next week each with
 * its rule's sentence, what the report is to the week after it in the
 * server's sentence, readiness as the Calendar shows it, and when the report
 * was written, with a button that writes it again.
 *
 * With no report it says the server's sentence of why, and offers to write
 * one only where one can be written. When the report's next week is the one
 * Generate makes now, nothing stands under the changes: Generate's button
 * below says "Generate from the report".
 *
 * Every number, verdict and sentence is the server's; the screen writes them
 * out and computes none (decisions D1 and D2).
 */
export function ReportBlock() {
  const headingId = useId()
  const asked = useAdaptationPlanning()

  return (
    <section
      id={SECTIONS.report.id}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('report')}
      </h2>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <p role="alert" className={own.failed}>
          {explain(asked.error)}
        </p>
      ) : (
        <Shown planning={asked.data} />
      )}
    </section>
  )
}

function Shown({ planning }: { planning: AdaptationPlanning }) {
  const { report, nothing, next } = planning
  return (
    <>
      {report !== null ? (
        <Report report={report} />
      ) : (
        nothing !== null && <p className={styles.says}>{nothing.sentence}</p>
      )}
      {/* For `generates` nothing more: Generate's button takes its label. */}
      {next !== null && next.case !== 'generates' && (
        <p className={own.next}>{next.sentence}</p>
      )}
      <div className={own.readiness}>
        <ReadinessLine readiness={planning.readiness} />
      </div>
      {report !== null ? (
        <WriteAgain
          written={`Written ${formatDateTime(report.made_at)}.`}
          label="Write it again now"
        />
      ) : (
        // Only a week generated and not reported on can have its report written.
        nothing?.case === 'not_written' && (
          <WriteAgain written={null} label="Write it now" />
        )
      )}
    </>
  )
}

function Report({ report }: { report: AdaptationReport }) {
  const wide = useWide()
  return (
    <>
      <p className={styles.says}>
        The week of {formatDays(report.week_start, report.week_end)}.
      </p>
      <LoadLine report={report} />
      {/* A week's sessions fold on a phone, and stand open on a wide screen. */}
      <details className={own.week} open={wide}>
        <summary className={own.summary}>Planned and done</summary>
        <ul className={own.sessions}>
          {report.sessions.map((one) => (
            <SessionLine key={one.id} session={one} />
          ))}
        </ul>
        {report.unplanned.length > 0 && (
          <>
            <h3 className={own.subheading}>Not planned</h3>
            <ul className={own.sessions}>
              {report.unplanned.map((one) => (
                <UnplannedLine key={one.id} activity={one} />
              ))}
            </ul>
          </>
        )}
      </details>
      <h3 className={own.subheading}>Changes for next week</h3>
      <ul className={own.changes}>
        {report.changes.map((one) => (
          <ChangeLine key={changeKey(one)} change={one} />
        ))}
      </ul>
      {/* Said once for every template's line; an older report has none. */}
      {report.what_counts !== null && (
        <p className={own.counts}>{report.what_counts}</p>
      )}
    </>
  )
}

/** The week's load done against its target, the server's ratio, and its verdict in words. */
function LoadLine({ report }: { report: AdaptationReport }) {
  const { target, done, ratio, verdict, unjudged } = report.load
  const percent = ratioWords(ratio)
  return (
    <p className={styles.says}>
      <span className={own.name}>Load</span>{' '}
      {done === null ? 'Not known yet' : formatNumber(done)}
      {target !== null && ` of a target of ${formatNumber(target)}`}
      {percent !== null && `, ${percent}`}.{' '}
      <strong>
        {verdict !== null
          ? LOAD_VERDICT_WORDS[verdict]
          : unjudged !== null && LOAD_UNJUDGED_WORDS[unjudged]}
      </strong>
    </p>
  )
}

/** "of 1 h planned, 101.7%": the planned number, and the server's ratio when it gave one. */
function ofPlanned(planned: string, ratio: number | null): string {
  const percent = ratioWords(ratio)
  return `of ${planned} planned${percent === null ? '' : `, ${percent}`}`
}

function SessionLine({ session }: { session: ReportSession }) {
  const { done } = session
  return (
    <li className={own.session}>
      <span>
        {formatDayOfWeek(session.day)}, {session.start}{' '}
        <Link to={`/calendar/planned/${session.id}`}>{session.title}</Link>
        {session.key && <span className={own.mark}>Key session</span>}
      </span>{' '}
      <strong>{classWords(session.kind, done !== null)}</strong>
      {done !== null && (
        <span className={own.done}>
          <Link to={`/calendar/activity/${done.id}`}>
            The activity of {formatWeekdayAndDay(done.day)}
          </Link>
          {done.adjacent && ', not on the day it was planned for'}:{' '}
          {done.seconds === null
            ? 'time not recorded'
            : `${formatDuration(done.seconds)} ${ofPlanned(formatDuration(session.seconds), done.time_ratio)}`}
          ;{' '}
          {done.load === null
            ? 'no load'
            : `load ${formatNumber(done.load)} ${ofPlanned(formatNumber(session.load), done.load_ratio)}`}
          .
        </span>
      )}
    </li>
  )
}

function UnplannedLine({ activity }: { activity: ReportUnplanned }) {
  const sport =
    SESSION_SPORTS[activity.sport as keyof typeof SESSION_SPORTS] ??
    activity.sport
  return (
    <li className={own.session}>
      <span>
        {formatDayOfWeek(activity.day)}{' '}
        <Link to={`/calendar/activity/${activity.id}`}>{sport}</Link>
      </span>
      {(activity.seconds !== null || activity.load !== null) && (
        <span className={own.done}>
          {[
            activity.seconds === null ? null : formatDuration(activity.seconds),
            activity.load === null
              ? null
              : `load ${formatNumber(activity.load)}`,
          ]
            .filter((part) => part !== null)
            .join(', ')}
          .
        </span>
      )}
    </li>
  )
}

const changeKey = (change: ReportChange) =>
  change.part === 'template' ? `template ${change.template_id}` : change.part

/** A change for the next week: what it is, with its numbers, then its rule's sentence as sent. */
function ChangeLine({ change }: { change: ReportChange }) {
  switch (change.part) {
    case 'basis':
      return (
        <li>
          <span className={own.what}>
            Next week&apos;s load starts from{' '}
            {formatNumber(change.reference_load)}, the load of the week of{' '}
            {formatDay(change.reference_monday)}.
          </span>{' '}
          {change.sentence}
        </li>
      )
    case 'template':
      return (
        <li>
          <span className={own.what}>{levelsInWords(change)}</span>{' '}
          {change.rule !== 'at_top' && (
            <>
              Sessions that count towards the next level: {change.counted} of{' '}
              {change.needed}.{' '}
            </>
          )}
          {change.sentence}
        </li>
      )
    case 'proposal':
      return (
        <li>
          <span className={own.what}>
            FTP proposed: {formatWatts(change.value)}, in force{' '}
            {formatWatts(change.in_force)}.
          </span>{' '}
          {change.sentence} <InSettings />
        </li>
      )
    case 'run_proposal':
      return (
        <li>
          <span className={own.what}>
            Threshold pace proposed: {written('threshold_pace', change.value)},
            in force {written('threshold_pace', change.in_force)}.
          </span>{' '}
          {change.sentence} <InSettings />
        </li>
      )
    case 'swim_proposal':
      return (
        <li>
          <span className={own.what}>
            CSS proposed: {written('css', change.value)}, in force{' '}
            {written('css', change.in_force)}.
          </span>{' '}
          {change.sentence} <InSettings />
        </li>
      )
  }
}

/** A proposal's way to the thresholds in Settings, where only the athlete confirms one. */
function InSettings() {
  return (
    <>
      <Link to={`/settings#${'thresholds' satisfies SectionId}`}>
        Look at it in Settings
      </Link>
      .
    </>
  )
}

/**
 * When the report was written, and the button that writes it again now. A
 * newer report, when the run stored one, comes with the block read again; a
 * refusal is the server's sentence, through `explain`.
 */
function WriteAgain({
  written,
  label,
}: {
  written: string | null
  label: string
}) {
  const client = useQueryClient()
  const [state, setState] = useState<Writing>({ phase: 'idle' })

  async function write() {
    setState({ phase: 'sending' })
    try {
      await runAdaptation()
      setState({ phase: 'idle' })
      askReportAgain(client)
    } catch (error) {
      setState({ phase: 'failed', error })
      // A refusal may say the week has moved on: the block asked again says
      // how things stand now. Not after any other failure, whose asking
      // again could only turn the block into its error.
      if (error instanceof ApiError && error.status === 409) {
        askReportAgain(client)
      }
    }
  }

  return (
    <div className={own.written}>
      {written !== null && <p className={own.when}>{written}</p>}
      <button
        type="button"
        className="button"
        disabled={state.phase === 'sending'}
        onClick={() => void write()}
      >
        {state.phase === 'sending' ? 'Writing…' : label}
      </button>
      {state.phase === 'failed' && (
        <p role="alert" className={styles.failure}>
          {explain(state.error)}
        </p>
      )}
    </div>
  )
}
