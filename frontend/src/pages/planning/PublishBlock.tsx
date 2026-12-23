import { useQueryClient } from '@tanstack/react-query'
import { useId, useRef, useState } from 'react'
import { Link } from 'react-router'
import { explain } from '../../api/explain'
import {
  askAgainAfterOutside,
  askAgainAfterPublish,
  checkOutside,
  publishStatusKey,
  runPublish,
  usePublishStatus,
  type OutsideSession,
  type PublishChecked,
  type PublishRun,
  type PublishStatus,
  type RaceLegToPublish,
} from '../../api/publish'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatWeekdayAndDate } from '../../format'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { useAnswerFocus } from './answerFocus'
import { OutsideAnswers } from './OutsideAnswers'
import styles from './planning.module.css'
import { publishWords, raceLegActionWords, raceLegWords } from './publishWords'
import { SECTIONS, sectionName } from './sections'

type State =
  | { phase: 'idle' }
  | { phase: 'sending' }
  | { phase: 'done'; run: PublishRun }
  | { phase: 'failed'; error: unknown }
  | { phase: 'checking' }
  | { phase: 'checked'; checked: PublishChecked }
  | { phase: 'check-failed'; error: unknown }

/**
 * Publish (spec 14.2, decided by the athlete on 2026-12-04, step 13 of stage
 * 2): what a publish would send to the athlete's Intervals.icu calendar, what
 * it would leave and remove, and the button that does it.
 *
 * Every count, day and verdict is the server's: whether anything is pending,
 * whether writes are on, and the sentence of sessions that cannot be sent.
 * What a publish did is said in a status region; a refusal or a failure is
 * `explain`'s sentence in an alert, and stays until the next attempt. Once a
 * publish has answered, or failed, the focus goes to the block's heading: the
 * button may be gone by then.
 *
 * The check for outside edits (spec 14.4, decided by the athlete on
 * 2026-12-09, step 21 of stage 3): when Intervals.icu was last looked at, the
 * button "Check for outside edits" once a session is sent, whether writes are
 * on or not (the check only reads), and the sessions the server lists as
 * edited outside, each with its two answers, those acknowledged under a
 * quieter line below those still warning. One of Publish and the check runs
 * at a time. What the check found is said from the server's counts.
 */
export function PublishBlock() {
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const client = useQueryClient()
  const asked = usePublishStatus()
  const [state, setState] = useState<State>({ phase: 'idle' })
  const words = useWords(publishWords)
  const raceLegsRan =
    state.phase === 'done' ? raceLegsRanInWords(state.run) : null

  async function check() {
    setState({ phase: 'checking' })
    try {
      const checked = await checkOutside()
      setState({ phase: 'checked', checked })
    } catch (error) {
      setState({ phase: 'check-failed', error })
    }
    // After a failure too: a check cut after it read may have stored marks.
    void askAgainAfterOutside(client)
    heading.current?.focus()
  }

  async function publish() {
    setState({ phase: 'sending' })
    try {
      const run = await runPublish()
      setState({ phase: 'done', run })
      askAgainAfterPublish(client)
    } catch (error) {
      setState({ phase: 'failed', error })
      // After any failure too, unlike a failed Generate: a failed publish may
      // have removed or sent part of its work, so the status and the planned
      // sessions are asked again and say what is stored now.
      askAgainAfterPublish(client)
    }
    heading.current?.focus()
  }

  return (
    <section
      id={SECTIONS.publish.id}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('publish')}
      </h2>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : (
        <>
          <Status
            status={asked.data}
            sending={state.phase === 'sending'}
            busy={state.phase === 'sending' || state.phase === 'checking'}
            onPublish={() => void publish()}
          />
          <Outside
            status={asked.data}
            checking={state.phase === 'checking'}
            busy={state.phase === 'sending' || state.phase === 'checking'}
            onCheck={() => void check()}
          />
        </>
      )}
      {/* There before anything is said in it, so that a screen reader hears it. */}
      <p role="status" className={styles.done}>
        {state.phase === 'done' && words.ran(state.run)}
        {/* What it did with race legs, on a line of its own in the same region. */}
        {raceLegsRan !== null && (
          <span className={styles.raceLegsDone}>{raceLegsRan}</span>
        )}
        {state.phase === 'checked' && checkedInWords(state.checked)}
      </p>
      {/*
       * The server's `look_failed`, never `looked`, which is false too when
       * there was nothing to look at (step 21 of stage 3).
       */}
      {state.phase === 'done' && state.run.look_failed && (
        <p className={styles.says}>{words.notLookedAfter}</p>
      )}
      {(state.phase === 'failed' || state.phase === 'check-failed') && (
        <p role="alert" className={styles.failure}>
          {explain(state.error)}
        </p>
      )}
    </section>
  )
}

function Status({
  status,
  sending,
  busy,
  onPublish,
}: {
  status: PublishStatus
  sending: boolean
  busy: boolean
  onPublish: () => void
}) {
  const words = useWords(publishWords)
  // A ruling of step 13: a count of 0 is left out for what changed and for
  // what to remove, which are there only now and then; what to send and what
  // was sent are always said.
  const figures = [
    { name: words.toSend, value: status.to_create, shown: true },
    {
      name: words.changed,
      value: status.to_update,
      shown: status.to_update > 0,
    },
    { name: words.alreadySent, value: status.unchanged, shown: true },
    {
      name: words.toRemove,
      value: status.to_remove,
      shown: status.to_remove > 0,
    },
  ].filter((one) => one.shown)

  return (
    <>
      {status.first_day !== null && status.last_day !== null && (
        <p className={styles.says}>
          {words.sends(status.first_day, status.last_day)}
        </p>
      )}
      <div role="group" aria-label={words.wouldDo}>
        <dl className={styles.figures}>
          {figures.map(({ name, value }) => (
            <div key={name} className={styles.figure}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
      {/*
       * A ruling approved with the plan (step 12 of stage 3): a skipped or a
       * deleted session's event is removed too, and the sentence says so.
       */}
      {status.to_remove > 0 && (
        <p className={styles.says}>{words.whyRemoved}</p>
      )}
      {status.cannot_sentence !== null && (
        <p className={`${styles.warning} ${styles.cannot}`}>
          {status.cannot_sentence}
        </p>
      )}
      <RaceLegs legs={status.race_legs} />
      {status.last_published_at !== null && (
        <p className={styles.says}>
          {words.lastPublished(status.last_published_at)}
        </p>
      )}
      {/*
       * A ruling of step 13: where writes are off, that is the one reason
       * given, whatever is pending; that there is nothing to send would only
       * matter once they are on.
       */}
      {!status.writes_allowed ? (
        <p className={styles.says}>{words.turnedOff}</p>
      ) : !status.pending ? (
        <p className={styles.says}>{words.nothingToSend}</p>
      ) : (
        <button
          type="button"
          className={`button ${styles.generate}`}
          disabled={busy}
          onClick={onPublish}
        >
          {sending ? words.publishing : words.publish}
        </button>
      )}
    </>
  )
}

/**
 * The race days inside the window (step B2 of stage 5): per race, its name
 * and day, and per leg its sport in plain words and what a publish would do with it,
 * in the server's order. Nothing when there is none.
 */
function RaceLegs({ legs }: { legs: RaceLegToPublish[] }) {
  const headingId = useId()
  const words = useWords(publishWords)
  const names = useWords(raceLegWords)
  const actions = useWords(raceLegActionWords)
  if (legs.length === 0) return null
  // The server's order is by day, then event: a race's legs stand together.
  const races: { goal_id: string; legs: RaceLegToPublish[] }[] = []
  for (const leg of legs) {
    const last = races.at(-1)
    if (last !== undefined && last.goal_id === leg.goal_id) last.legs.push(leg)
    else races.push({ goal_id: leg.goal_id, legs: [leg] })
  }
  return (
    <>
      <h3 id={headingId} className={styles.subheading}>
        {words.raceDays}
      </h3>
      <ul aria-labelledby={headingId} className={styles.raceDays}>
        {races.map((race) => {
          const [first] = race.legs as [RaceLegToPublish]
          const raceId = `${headingId}-${race.goal_id}`
          return (
            <li
              key={race.goal_id}
              aria-labelledby={raceId}
              className={styles.raceDay}
            >
              <p id={raceId} className={styles.outsideWhen}>
                {words.raceOn(
                  <Link to={`/calendar/event/${race.goal_id}`}>
                    {first.event_name}
                  </Link>,
                  first.day,
                )}
              </p>
              <ul className={styles.raceLegs}>
                {race.legs.map((leg) => (
                  <li key={`${leg.leg} ${leg.action}`}>
                    {words.raceLeg(
                      names[leg.sport],
                      leg.action === 'cannot'
                        ? (leg.cannot_sentence ?? '')
                        : actions[leg.action],
                    )}
                  </li>
                ))}
              </ul>
            </li>
          )
        })}
      </ul>
    </>
  )
}

/** What a publish did with race legs, from its own counts; null when it had none. */
function raceLegsRanInWords(run: PublishRun): string | null {
  const counts = [
    run.race_legs_created,
    run.race_legs_updated,
    run.race_legs_removed,
    run.race_legs_unchanged,
    run.race_legs_cannot,
  ]
  return counts.every((count) => count === 0)
    ? null
    : wordsNow(publishWords).raceLegsRan(run)
}

/**
 * The check for outside edits and what it found: when Intervals.icu was last
 * looked at, the button, and the sessions the server lists, in its order
 * within each group. Shown once a session is already sent, by the server's
 * counts; with nothing sent there is nothing to look at.
 */
function Outside({
  status,
  checking,
  busy,
  onCheck,
}: {
  status: PublishStatus
  checking: boolean
  busy: boolean
  onCheck: () => void
}) {
  const headingId = useId()
  const words = useWords(publishWords)
  // The answers ask the status again; the focus moves once it is shown.
  const returnFocus = useAnswerFocus(publishStatusKey, status)
  const sent = status.unchanged > 0 || status.to_update > 0
  // Split by the server's answer alone, each in the server's order.
  const warning = status.outside.filter((one) => one.answer !== 'acknowledged')
  const acknowledged = status.outside.filter(
    (one) => one.answer === 'acknowledged',
  )
  const item = (one: OutsideSession) => (
    <li
      key={one.id}
      className={styles.outsideItem}
      data-answer={one.answer ?? undefined}
      aria-labelledby={`${headingId}-${one.id}`}
    >
      <p id={`${headingId}-${one.id}`} className={styles.outsideWhen}>
        {formatWeekdayAndDate(one.day)}, {one.start} ·{' '}
        <Link to={`/calendar/planned/${one.id}`}>{one.title}</Link>
      </p>
      {/* Every session the server lists here is one a publish sends now. */}
      <OutsideAnswers
        id={one.id}
        outside={one}
        takesAnswer
        returnFocus={returnFocus}
      />
    </li>
  )

  return (
    <>
      {sent && (
        <>
          <p className={styles.says}>
            {status.checked_at === null
              ? words.neverLookedAt
              : words.lastLookedAt(status.checked_at)}
          </p>
          <button
            type="button"
            className={`button ${styles.generate}`}
            disabled={busy}
            onClick={onCheck}
          >
            {checking ? words.checking : words.check}
          </button>
        </>
      )}
      {status.outside.length > 0 && (
        <>
          <h3 id={headingId} className={styles.subheading}>
            {words.editedOutside}
          </h3>
          {warning.length > 0 && (
            <ul aria-labelledby={headingId} className={styles.raceDays}>
              {warning.map(item)}
            </ul>
          )}
          {acknowledged.length > 0 && (
            <>
              <p className={styles.outsideQuiet}>{words.acknowledged}</p>
              <ul
                aria-label={words.acknowledged}
                className={styles.outsideList}
              >
                {acknowledged.map(item)}
              </ul>
            </>
          )}
        </>
      )}
    </>
  )
}

/** What a check for outside edits found, from its own counts. */
function checkedInWords(checked: PublishChecked): string {
  const words = wordsNow(publishWords)
  if (!checked.looked) return words.nothingToLookAt
  return checked.edited_outside === 0
    ? words.lookedNone(checked)
    : words.lookedFound(checked)
}
