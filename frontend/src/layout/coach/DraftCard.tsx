import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router'
import { generateFromDraft } from '../../api/coach'
import { explain } from '../../api/explain'
import type { DraftSession, DraftWeek, ShownDraft } from '../../api/types'
import {
  formatDayOfWeek,
  formatDuration,
  formatHours,
  formatNumber,
} from '../../format'
import { sharedCalendarWords } from '../../pages/calendar/sharedCalendarWords'
import { summaryWords } from '../../pages/calendar/summaryWords'
import { plannedSessionWords } from '../../pages/calendar/plannedSessionWords'
import {
  briefLinesNow,
  partsLeftNow,
  partsOfDraft,
} from '../../pages/planning/briefLines'
import { generateButtonWords } from '../../pages/planning/generateWords'
import {
  brickInLineWords,
  planWords,
  setByWords,
} from '../../pages/planning/planWords'
import { ReplaceQuestion } from '../../pages/planning/ReplaceQuestion'
import { sessionSportWords } from '../../pages/planning/sessionWords'
import { weekFigureWords, weekWords } from '../../pages/planning/weekWords'
import { leftOutSentenceNow, standingAlone } from '../../pages/planning/words'
import { useWords } from '../../words/useLanguage'
import { frameWords } from '../frameWords'
import { byDay } from './byDay'
import styles from './coach.module.css'
import { DraftWarnings } from './DraftWarnings'
import {
  draftButtonWords,
  draftHeadingWords,
  draftStandingWords,
  draftWords,
} from './draftWords'

type State =
  | { phase: 'idle' }
  | { phase: 'asking' }
  | { phase: 'sending' }
  | { phase: 'failed'; error: unknown }

/** What a draft says of itself once it is no longer offered, by the name of its words. */
const DRAFT_SAYS = {
  generated: 'briefUsed',
  replaced: 'replaced',
  past: 'generateMovedOn',
} as const

/**
 * A draft of a week's brief by the coach (step C3 of the coach), under the
 * reply of its turn, drawn from the conversation as stored: the brief in
 * Planning's lines and words, the parts it did not set, the coach's
 * reason, the week the engine built from it, and what can be done with it
 * now.
 *
 * Where it stands is the server's, worked out at each read (`standing`, and
 * `planned` and `edited` of an offered one): this card judges nothing. Its
 * Generate sends only whether to replace; the server reads the brief from the
 * stored draft. A week already planned is replaced only after Planning's own
 * question. A refusal is the server's sentence, through `explain`, and stays
 * until the next press, while the conversation and the plan are asked again.
 */
export function DraftCard({
  conversationId,
  draft,
  onLeave,
}: {
  conversationId: string
  draft: ShownDraft
  /** The athlete follows the link to Planning. */
  onLeave: () => void
}) {
  const words = useWords(draftWords)
  const headings = useWords(draftHeadingWords)
  const standings = useWords(draftStandingWords)
  const buttons = useWords(draftButtonWords)
  const { sending } = useWords(generateButtonWords)
  const { seeIt } = useWords(summaryWords)
  const { planning } = useWords(frameWords)
  const ofTheWeek = useWords(weekWords)
  const headingId = useId()
  const client = useQueryClient()
  const button = useRef<HTMLButtonElement>(null)
  const [state, setState] = useState<State>({ phase: 'idle' })
  const parts = partsOfDraft(draft.brief)
  const lines = briefLinesNow(parts)
  const left = partsLeftNow(
    parts,
    draft.week.by_sport.map((one) => one.sport),
  )

  // The refusal of the last press, in words; left out when it is the very
  // sentence the card now says of where the draft stands, so it is said once.
  const standingSays =
    draft.standing === 'offered' ? null : standings[DRAFT_SAYS[draft.standing]]
  const said = state.phase === 'failed' ? explain(state.error) : null
  const refusal = said === standingSays ? null : said

  async function generate(replace: boolean) {
    setState({ phase: 'sending' })
    try {
      await generateFromDraft(client, conversationId, draft.id, replace)
      setState({ phase: 'idle' })
    } catch (error) {
      setState({ phase: 'failed', error })
    }
  }

  // The question was left: once the button is back, it takes the focus.
  const kept = useRef(false)
  useEffect(() => {
    if (kept.current && state.phase === 'idle') {
      kept.current = false
      button.current?.focus()
    }
  }, [state])

  const keep = () => {
    kept.current = true
    setState({ phase: 'idle' })
  }

  return (
    <article aria-labelledby={headingId} className={styles.draft}>
      <h3 id={headingId}>{headings.brief(draft.week_start, draft.week_end)}</h3>
      {lines.length > 0 && (
        <ul aria-label={words.theBrief} className={styles.draftList}>
          {lines.map(({ code, name, value }) => (
            <li key={code}>
              <span className={styles.draftName}>
                {ofTheWeek.briefLine(name)}
              </span>{' '}
              {value}
            </li>
          ))}
        </ul>
      )}
      {left.length > 0 && (
        <p>
          <span className={styles.draftName}>{words.notSet}</span>{' '}
          {words.partsNotSet(left)}
        </p>
      )}
      <p>
        <span className={styles.draftName}>
          {ofTheWeek.briefLine(ofTheWeek.why)}
        </span>{' '}
        {draft.brief.why}
      </p>
      {/* A generated draft's week is on Planning, as stored: the link leads there. */}
      {draft.standing !== 'generated' && <DraftedWeek week={draft.week} />}
      {draft.standing === 'offered' &&
        (state.phase === 'asking' ? (
          <ReplaceQuestion
            weekStart={draft.week_start}
            weekEnd={draft.week_end}
            edited={draft.edited}
            onReplace={() => void generate(true)}
            onKeep={keep}
          />
        ) : (
          <button
            ref={button}
            type="button"
            className="button"
            disabled={state.phase === 'sending'}
            onClick={() =>
              draft.planned
                ? setState({ phase: 'asking' })
                : void generate(false)
            }
          >
            {state.phase === 'sending' ? sending : buttons.generate}
          </button>
        ))}
      {draft.standing === 'generated' && (
        <>
          <p>{standingSays}</p>
          <p>
            <Link to="/planning" onClick={onLeave}>
              {seeIt(planning)}
            </Link>
          </p>
        </>
      )}
      {(draft.standing === 'replaced' || draft.standing === 'past') && (
        <p>{standingSays}</p>
      )}
      {refusal !== null && (
        <p role="alert" className={styles.problem}>
          {refusal}
        </p>
      )}
    </article>
  )
}

/**
 * The week the engine built from the draft, as the server gave it: its
 * figures, then each day that holds a session, in the server's order. Every
 * number is the server's, formatted; nothing is added up here.
 */
function DraftedWeek({ week }: { week: DraftWeek }) {
  const words = useWords(draftWords)
  const names = useWords(weekFigureWords)
  const ofTheWeek = useWords(weekWords)
  const { plannedLoad } = useWords(plannedSessionWords)
  const { setBy } = useWords(planWords)
  const setByNames = useWords(setByWords)
  const headingId = useId()
  // A week of the bike alone says no sport beside its sessions, as Planning's.
  const sayTheSport = week.by_sport.some((one) => one.sport !== 'bike')
  const figures = [
    {
      code: 'target',
      name: names.targetLoad,
      value: formatNumber(week.target_load),
    },
    {
      code: 'set by',
      name: setBy,
      value: standingAlone(setByNames[week.set_by]),
    },
    { code: 'load', name: plannedLoad, value: formatNumber(week.load) },
    {
      code: 'time',
      name: names.time,
      value: formatHours(week.planned_seconds),
    },
  ]
  return (
    <section aria-labelledby={headingId}>
      <h4 id={headingId}>{words.weekItMakes}</h4>
      <div role="group" aria-label={ofTheWeek.inNumbers}>
        <dl className={styles.draftFigures}>
          {figures.map(({ code, name, value }) => (
            <div key={code}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
      <ol aria-label={ofTheWeek.days} className={styles.draftDays}>
        {byDay(week.sessions).map(({ day, sessions }) => (
          <li key={day}>
            <p className={styles.draftDay}>{formatDayOfWeek(day)}</p>
            <ul className={styles.draftSessions}>
              {sessions.map((one, index) => (
                <DraftedSession
                  key={index}
                  session={one}
                  sayTheSport={sayTheSport}
                />
              ))}
            </ul>
          </li>
        ))}
      </ol>
      {week.left_out.map((one) => (
        <p key={one.day}>{leftOutSentenceNow(one)}</p>
      ))}
      {/* A load asked above the most is kept with the ramp rule's warning (step C4 of the coach). */}
      <DraftWarnings warnings={week.warnings} />
    </section>
  )
}

/** A session of the drafted week: what, when, how long and its load; a key session and a brick's leg in words. */
function DraftedSession({
  session,
  sayTheSport,
}: {
  session: DraftSession
  sayTheSport: boolean
}) {
  const words = useWords(draftWords)
  const sports = useWords(sessionSportWords)
  const bricks = useWords(brickInLineWords)
  const shared = useWords(sharedCalendarWords)
  return (
    <li>
      <p className={styles.draftTitle}>{session.title}</p>
      <p className={styles.draftNumbers}>
        {sayTheSport && <span>{sports[session.sport]}</span>}
        {session.brick_kind !== null &&
          session.brick_leg !== null &&
          session.brick_legs !== null && (
            <span>
              {words.brickLeg(
                bricks[session.brick_kind],
                session.brick_leg,
                session.brick_legs,
              )}
            </span>
          )}
        <span>{session.start}</span>
        <span>{formatDuration(session.length_seconds)}</span>
        <span>{shared.load(formatNumber(session.load))}</span>
      </p>
      {session.key && <p className={styles.draftKey}>{shared.keySession}</p>}
    </li>
  )
}
