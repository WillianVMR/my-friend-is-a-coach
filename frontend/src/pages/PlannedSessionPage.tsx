import { useId } from 'react'
import { Link, useParams } from 'react-router'
import {
  plannedSessionKey,
  usePlannedSession,
  type PlannedSessionDetail,
} from '../api/plan'
import type { SessionSnapshot } from '../api/types'
import { Pending } from '../components/Pending'
import { Problem } from '../components/Problem'
import {
  formatDateTime,
  formatDuration,
  formatHeartRate,
  formatNumber,
  formatPace,
  formatWatts,
  formatWeekdayAndDate,
} from '../format'
import { AskAboutThis } from '../layout/coach/AskAboutThis'
import { frameWords } from '../layout/frameWords'
import { wordsNow } from '../words/catalog'
import { useWords } from '../words/useLanguage'
import styles from './calendar/activity.module.css'
import { Fuel } from './calendar/Fuel'
import { WhatWasDone } from './calendar/Matched'
import { unpairedWords } from './calendar/matchingWords'
import own from './calendar/planned.module.css'
import {
  environmentWords,
  plannedSessionWords,
} from './calendar/plannedSessionWords'
import {
  plannedSportWords,
  sharedCalendarWords,
} from './calendar/sharedCalendarWords'
import { StepList } from './calendar/Steps'
import { useAnswerFocus } from './planning/answerFocus'
import { OutsideAnswers } from './planning/OutsideAnswers'
import { brickWords } from './planning/sessionWords'
import { doubleSentenceNow, sessionMarksNow } from './planning/words'
import titles from './Screen.module.css'

/**
 * One planned session (spec 4.1 and 14.3, step 12): when and where it is,
 * how long, its planned load, why it is in its week, its steps with their
 * targets, the workout text that would be sent to Intervals.icu, and whether
 * it is published (step 13).
 *
 * It belongs to the Calendar, like the page of an activity, and stays marked
 * in the navigation. The way back names the session's day, so it returns to
 * the month on a wide screen and to the week on a phone; a second way leads
 * to Planning.
 *
 * Every number is the server's, the percentages beside a target included;
 * nothing here works one out (decisions D1 and D2).
 */
export function PlannedSessionPage() {
  const { id = '' } = useParams()
  const asked = usePlannedSession(id)
  const words = useWords(plannedSessionWords)
  const shared = useWords(sharedCalendarWords)
  const { planning } = useWords(frameWords)

  return (
    <>
      <p className={styles.back}>
        <Link
          to={
            asked.data
              ? { pathname: '/calendar', search: `?day=${asked.data.day}` }
              : '/calendar'
          }
        >
          <span aria-hidden="true">{'‹'} </span>
          {shared.backToCalendar}
        </Link>
      </p>
      {asked.isPending ? (
        <>
          <h1 className={titles.title}>{words.plannedSession}</h1>
          <Pending />
        </>
      ) : asked.isError ? (
        <>
          <h1 className={titles.title}>{words.plannedSession}</h1>
          <Problem
            error={asked.error}
            retrying={asked.isFetching}
            onRetry={() => void asked.refetch()}
          />
        </>
      ) : (
        <Detail session={asked.data} />
      )}
      <p className={styles.out}>
        <Link to="/planning">{words.openPlanning(planning)}</Link>
      </p>
    </>
  )
}

function Detail({ session }: { session: PlannedSessionDetail }) {
  const words = useWords(plannedSessionWords)
  const shared = useWords(sharedCalendarWords)
  const sports = useWords(plannedSportWords)
  const environments = useWords(environmentWords)
  const bricks = useWords(brickWords)
  const unpaired = useWords(unpairedWords)
  const { planning, settings } = useWords(frameWords)
  const stepsId = useId()
  const sentId = useId()
  // An answer to an edit outside asks the session again; the focus moves once it is shown.
  const returnFocus = useAnswerFocus(plannedSessionKey(session.id), session)
  // Changed by hand, locked, skipped, breaking a rule, edited outside: words
  // read from the server's fields (rulings approved with the plan, step 12
  // of stage 3). Missed, since stage 4, is the server's verdict too (13.1).
  const marks = [
    ...sessionMarksNow(session),
    ...(session.missed ? [unpaired.missed] : []),
  ]
  const what = [
    sports[session.sport],
    `${formatWeekdayAndDate(session.day)}, ${session.start}`,
    environments[session.environment],
  ].join(' · ')

  return (
    <>
      <h1 className={titles.title}>{session.title}</h1>
      <p className={styles.what}>{what}</p>
      {session.brick !== null && (
        <p className={own.leg}>
          {words.brickLeg(
            session.brick.leg,
            session.brick.legs,
            bricks[session.brick.kind].toLowerCase(),
          )}
        </p>
      )}
      {session.double !== null && (
        <p className={own.leg}>{doubleSentenceNow(session.double)}</p>
      )}
      {marks.length > 0 && (
        <p className={own.marks}>
          {marks.map((mark) => (
            <span key={mark}>{mark}</span>
          ))}
        </p>
      )}
      {/*
       * A session the coach wrote (step C4 of the coach): "Written by the
       * coach" is among its marks, and its purpose, the coach's words as
       * stored, is said under them.
       */}
      {session.purpose !== null && (
        <p className={own.purpose}>{session.purpose}</p>
      )}
      {/* Editing lives on Planning (spec 4.1): every planned session leads there. */}
      <p className={own.change}>
        <Link to="/planning">{words.change(planning)}</Link>
      </p>
      <AskAboutThis
        workout={{
          kind: 'planned_session',
          id: session.id,
          day: session.day,
          title: session.title,
        }}
        paragraph={own.ask}
      />

      <div role="group" aria-label={shared.numbers} className={styles.section}>
        <dl className={styles.numbers}>
          <div className={styles.number}>
            <dt>{words.length}</dt>
            <dd>{formatDuration(session.seconds)}</dd>
          </div>
          <div className={styles.number}>
            <dt>{words.plannedLoad}</dt>
            <dd>{formatNumber(session.load)}</dd>
          </div>
        </dl>
        {session.key && <p className={own.key}>{shared.keySession}</p>}
        {/*
         * A benchmark ride says what it is in place of its reason, which would
         * call it easy riding that brings the week to its load; then its two
         * numbers and why its FTP may not be today's, all the server's.
         */}
        {session.benchmark === null ? (
          <p className={styles.note}>{session.reason.sentence}</p>
        ) : (
          <>
            <p className={styles.note}>{session.benchmark.about}</p>
            <p className={own.after}>
              {words.benchmarkAt(
                formatWatts(session.benchmark.steady_w),
                formatWatts(session.benchmark.ftp_w),
              )}
            </p>
            <p className={own.after}>{session.benchmark.why_its_ftp}</p>
          </>
        )}
        {/*
         * A marker goal's threshold test (step 16 of stage 3, part 2): what to
         * do once it is done, the server's sentence as given, and where the
         * thresholds are confirmed. Nothing confirms itself.
         */}
        {session.test !== null && (
          <p className={own.after}>
            {session.test.after}{' '}
            <Link to="/settings#thresholds">
              {words.thresholdsIn(settings)}
            </Link>
          </p>
        )}
      </div>

      {/* The activity that carried it out (spec 13.1); nothing when none did. */}
      {session.done !== null && (
        <WhatWasDone
          done={session.done}
          seconds={session.seconds}
          load={session.load}
        />
      )}

      <section aria-labelledby={stepsId} className={styles.section}>
        <h2 id={stepsId} className={styles.heading}>
          {shared.steps}
        </h2>
        <div
          role="group"
          aria-label={words.thresholds}
          className={own.thresholds}
        >
          <p className={own.from}>{words.targetsFrom}</p>
          <dl className={styles.numbers}>
            {thresholdsOf(session).map(({ name, value }) => (
              <div key={name} className={styles.number}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </div>
        <StepList steps={session.steps} sport={session.sport} />
      </section>

      <Fuel fuel={session.fuel} doneBy={session.done?.activity_id ?? null} />

      <section aria-labelledby={sentId} className={styles.section}>
        <h2 id={sentId} className={styles.heading}>
          {words.toBeSent}
        </h2>
        {/*
         * Decided by the athlete on 2026-12-04 (step 13 of stage 2):
         * "Published" with the time it was last sent, in place of "Not
         * published". The heading stays "To be sent", a ruling of step 13:
         * the text is what a publish sends, now or again.
         */}
        <p className={own.status}>
          {session.published
            ? session.published_at === null
              ? words.published
              : words.publishedOn(formatDateTime(session.published_at))
            : words.notPublished}
        </p>
        {/* The verdict is the server's: the screen compares no lengths. */}
        {session.length_agrees === false && session.remote_seconds !== null && (
          <p className={styles.said}>
            {words.anotherLength(
              formatDuration(session.remote_seconds),
              formatDuration(session.seconds),
            )}
          </p>
        )}
        {/*
         * Edited outside (spec 14.4, step 21 of stage 3): what the check
         * found and the two answers, all the server's; neither answer when
         * the server says a publish no longer sends the session.
         */}
        {session.edited_outside !== null && (
          <OutsideAnswers
            id={session.id}
            outside={session.edited_outside}
            takesAnswer={session.edited_outside.takes_answer}
            returnFocus={returnFocus}
          />
        )}
        {/* No text from the server: steps against both FTP and LTHR (spec 14.3). */}
        {session.text === null ? (
          <p className={styles.said}>{words.noText}</p>
        ) : (
          <pre className={own.text}>{session.text}</pre>
        )}
      </section>
    </>
  )
}

/**
 * The thresholds of the session's own sport that its targets came from: the
 * bike's FTP and LTHR for a ride, the threshold pace for a run, the CSS for a
 * swim. A plan of several sports holds them all; a session reads its own.
 */
function thresholdsOf(session: PlannedSessionDetail) {
  const {
    ftp,
    lthr,
    threshold_pace: pace,
    css,
    run_lthr: runLthr,
  }: SessionSnapshot = session.snapshot
  const words = wordsNow(plannedSessionWords)
  const none = words.noThreshold
  switch (session.sport) {
    case 'bike':
      return [
        { name: 'FTP', value: ftp === null ? none : formatWatts(ftp) },
        {
          name: 'LTHR',
          value: lthr === null ? none : formatHeartRate(lthr),
        },
      ]
    case 'run':
      return [
        {
          name: words.thresholdPace,
          value: pace === null ? none : `${formatPace(pace)}/km`,
        },
        // The run's LTHR only when the snapshot holds it: only a run's heart
        // rate ceiling reads it (the Norwegian step of stage 3).
        ...(runLthr === null
          ? []
          : [{ name: 'LTHR', value: formatHeartRate(runLthr) }]),
      ]
    case 'swim':
      return [
        {
          name: 'CSS',
          value: css === null ? none : `${formatPace(css)}/100 m`,
        },
      ]
  }
}
