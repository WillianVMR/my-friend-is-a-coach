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
  ReportCarried,
  ReportChange,
  ReportSession,
  ReportUnplanned,
} from '../../api/types'
import { Pending } from '../../components/Pending'
import { formatDayOfWeek, formatDuration } from '../../format'
import { frameWords } from '../../layout/frameWords'
import type { WordsOf } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { ratioWords } from '../calendar/match'
import { ReadinessLine } from '../calendar/Readiness'
import { sharedCalendarWords } from '../calendar/sharedCalendarWords'
import { useWide } from '../calendar/useWide'
import { type SectionId } from '../settings/sections'
import styles from './planning.module.css'
import { SECTIONS, sectionName } from './sections'
import own from './report.module.css'
import {
  doneLineWords,
  loadLineWords,
  loadUnjudgedWords,
  loadVerdictWords,
  reportBlockWords,
  unplannedLineWords,
} from './reportBlockWords'
import { classWords, levelsInWordsNow } from './reportWords'
import { sessionSportWords } from './sessionWords'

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
  const words = useWords(reportBlockWords)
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
          written={words.writtenOn(report.made_at)}
          label={words.writeAgain}
        />
      ) : (
        // Only a week generated and not reported on can have its report written.
        nothing?.case === 'not_written' && (
          <WriteAgain written={null} label={words.write} />
        )
      )}
    </>
  )
}

function Report({ report }: { report: AdaptationReport }) {
  const words = useWords(reportBlockWords)
  const wide = useWide()
  return (
    <>
      <p className={styles.says}>
        {words.weekOf(report.week_start, report.week_end)}
      </p>
      <LoadLine report={report} />
      {/* A week's sessions fold on a phone, and stand open on a wide screen. */}
      <details className={own.week} open={wide}>
        <summary className={own.summary}>{words.plannedAndDone}</summary>
        <ul className={own.sessions}>
          {report.sessions.map((one) => (
            <SessionLine key={one.id} session={one} />
          ))}
        </ul>
        {report.unplanned.length > 0 && (
          <>
            <h3 className={own.subheading}>{words.notPlanned}</h3>
            <ul className={own.sessions}>
              {report.unplanned.map((one) => (
                <UnplannedLine key={one.id} activity={one} />
              ))}
            </ul>
          </>
        )}
      </details>
      <h3 className={own.subheading}>{words.nextWeek}</h3>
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
  const words = useWords(loadLineWords)
  const verdicts = useWords(loadVerdictWords)
  const unjudgeds = useWords(loadUnjudgedWords)
  const { target, done, ratio, verdict, unjudged } = report.load
  const percent = ratioWords(ratio)
  return (
    <p className={styles.says}>
      {done === null
        ? target === null
          ? words.unknown()
          : words.unknownOfTarget(target)
        : target === null
          ? words.alone(done)
          : percent === null
            ? words.ofTargetAlone(done, target)
            : words.ofTarget(done, target, percent)}{' '}
      <strong>
        {verdict !== null
          ? verdicts[verdict]
          : unjudged !== null && unjudgeds[unjudged]}
      </strong>
    </p>
  )
}

function SessionLine({ session }: { session: ReportSession }) {
  const { keySession } = useWords(sharedCalendarWords)
  const { done } = session
  return (
    <li className={own.session}>
      <span>
        {formatDayOfWeek(session.day)}, {session.start}{' '}
        <Link to={`/calendar/planned/${session.id}`}>{session.title}</Link>
        {session.key && <span className={own.mark}>{keySession}</span>}
      </span>{' '}
      <strong>{classWords(session.kind, done !== null)}</strong>
      {done !== null && (
        <span className={own.done}>
          <DoneLine session={session} done={done} />
        </span>
      )}
    </li>
  )
}

/** The activity that carried a session out, its time and its load, each beside the planned one with the server's ratio. */
function DoneLine({
  session,
  done,
}: {
  session: ReportSession
  done: ReportCarried
}) {
  const words = useWords(doneLineWords)
  const link = (
    <Link to={`/calendar/activity/${done.id}`}>
      {words.activityOf(done.day)}
    </Link>
  )
  return words.line(
    done.adjacent ? words.onAnotherDay(link) : link,
    timeDone(session, done, words),
    loadDone(session, done, words),
  )
}

type DoneLineWords = WordsOf<typeof doneLineWords.en>

function timeDone(
  session: ReportSession,
  done: ReportCarried,
  words: DoneLineWords,
): string {
  if (done.seconds === null) return words.noTime
  const time = formatDuration(done.seconds)
  const planned = formatDuration(session.seconds)
  const percent = ratioWords(done.time_ratio)
  return percent === null
    ? words.timeOfAlone(time, planned)
    : words.timeOf(time, planned, percent)
}

function loadDone(
  session: ReportSession,
  done: ReportCarried,
  words: DoneLineWords,
): string {
  if (done.load === null) return words.noLoad
  const percent = ratioWords(done.load_ratio)
  return percent === null
    ? words.loadOfAlone(done.load, session.load)
    : words.loadOf(done.load, session.load, percent)
}

function UnplannedLine({ activity }: { activity: ReportUnplanned }) {
  const words = useWords(unplannedLineWords)
  const sports = useWords(sessionSportWords)
  const { seconds, load } = activity
  return (
    <li className={own.session}>
      <span>
        {formatDayOfWeek(activity.day)}{' '}
        <Link to={`/calendar/activity/${activity.id}`}>
          {sports[activity.sport as keyof typeof sports] ?? activity.sport}
        </Link>
      </span>
      {(seconds !== null || load !== null) && (
        <span className={own.done}>
          {seconds === null
            ? load !== null && words.loadAlone(load)
            : load === null
              ? words.timeAlone(formatDuration(seconds))
              : words.timeAndLoad(formatDuration(seconds), load)}
        </span>
      )}
    </li>
  )
}

const changeKey = (change: ReportChange) =>
  change.part === 'template' ? `template ${change.template_id}` : change.part

/** A change for the next week: what it is, with its numbers, then its rule's sentence as sent. */
function ChangeLine({ change }: { change: ReportChange }) {
  const words = useWords(reportBlockWords)
  switch (change.part) {
    case 'basis':
      return (
        <li>
          <span className={own.what}>
            {words.basis(change.reference_load, change.reference_monday)}
          </span>{' '}
          {change.sentence}
        </li>
      )
    case 'template':
      return (
        <li>
          <span className={own.what}>{levelsInWordsNow(change)}</span>{' '}
          {change.rule !== 'at_top' && (
            <>{words.counted(change.counted, change.needed)} </>
          )}
          {change.sentence}
        </li>
      )
    case 'proposal':
      return (
        <li>
          <span className={own.what}>
            {words.ftpProposed(change.value, change.in_force)}
          </span>{' '}
          {change.sentence} <InSettings />
        </li>
      )
    case 'run_proposal':
      return (
        <li>
          <span className={own.what}>
            {words.paceProposed(change.value, change.in_force)}
          </span>{' '}
          {change.sentence} <InSettings />
        </li>
      )
    case 'swim_proposal':
      return (
        <li>
          <span className={own.what}>
            {words.cssProposed(change.value, change.in_force)}
          </span>{' '}
          {change.sentence} <InSettings />
        </li>
      )
  }
}

/** A proposal's way to the thresholds in Settings, where only the athlete confirms one. */
function InSettings() {
  const words = useWords(reportBlockWords)
  const { settings } = useWords(frameWords)
  return (
    <>
      <Link to={`/settings#${'thresholds' satisfies SectionId}`}>
        {words.lookAtIt(settings)}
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
  const words = useWords(reportBlockWords)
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
        {state.phase === 'sending' ? words.writing : label}
      </button>
      {state.phase === 'failed' && (
        <p role="alert" className={styles.failure}>
          {explain(state.error)}
        </p>
      )}
    </div>
  )
}
