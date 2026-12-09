import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router'
import { generateFromDraft } from '../../api/coach'
import { explain } from '../../api/explain'
import type { DraftSession, DraftWeek, ShownDraft } from '../../api/types'
import {
  formatDay,
  formatDayOfWeek,
  formatDuration,
  formatHours,
  formatNumber,
} from '../../format'
import {
  briefLines,
  partsLeft,
  partsOfDraft,
} from '../../pages/planning/briefLines'
import { ReplaceQuestion } from '../../pages/planning/ReplaceQuestion'
import {
  BRICK_NAMES,
  SESSION_SPORTS,
  SET_BY_NAMES,
  leftOutSentence,
} from '../../pages/planning/words'
import styles from './coach.module.css'

type State =
  | { phase: 'idle' }
  | { phase: 'asking' }
  | { phase: 'sending' }
  | { phase: 'failed'; error: unknown }

/** What a draft says of itself once it is no longer offered. */
const DRAFT_SAYS = {
  generated: 'This week is planned with this brief.',
  replaced: 'A newer draft replaced this one.',
  past: 'Generate no longer makes this week.',
} as const

/**
 * A draft of a week's brief by the coach (step C3 of the coach), under the
 * reply of its turn, drawn from the conversation as stored: the brief in
 * Planning's lines and words, what it left to the methodology, the coach's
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
  const headingId = useId()
  const client = useQueryClient()
  const button = useRef<HTMLButtonElement>(null)
  const [state, setState] = useState<State>({ phase: 'idle' })
  const week = `the week of ${formatDay(draft.week_start)} to ${formatDay(draft.week_end)}`
  const parts = partsOfDraft(draft.brief)
  const lines = briefLines(parts)
  const left = partsLeft(
    parts,
    draft.week.by_sport.map((one) => one.sport),
  )

  // The refusal of the last press, in words; left out when it is the very
  // sentence the card now says of where the draft stands, so it is said once.
  const standingSays =
    draft.standing === 'offered' ? null : DRAFT_SAYS[draft.standing]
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
      <h3 id={headingId}>The coach&apos;s brief for {week}</h3>
      {lines.length > 0 && (
        <ul aria-label="The brief" className={styles.draftList}>
          {lines.map(({ name, value }) => (
            <li key={name}>
              <span className={styles.draftName}>{name}:</span> {value}
            </li>
          ))}
        </ul>
      )}
      {left.length > 0 && (
        <p>
          <span className={styles.draftName}>Left to the methodology:</span>{' '}
          {left.map((one) => one.toLowerCase()).join(', ')}.
        </p>
      )}
      <p>
        <span className={styles.draftName}>Why:</span> {draft.brief.why}
      </p>
      {/* A generated draft's week is on Planning, as stored: the link leads there. */}
      {draft.standing !== 'generated' && <DraftedWeek week={draft.week} />}
      {draft.standing === 'offered' &&
        (state.phase === 'asking' ? (
          <ReplaceQuestion
            week={week}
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
            {state.phase === 'sending' ? 'Generating…' : 'Generate this week'}
          </button>
        ))}
      {draft.standing === 'generated' && (
        <>
          <p>{DRAFT_SAYS.generated}</p>
          <p>
            <Link to="/planning" onClick={onLeave}>
              See it on Planning
            </Link>
          </p>
        </>
      )}
      {(draft.standing === 'replaced' || draft.standing === 'past') && (
        <p>{DRAFT_SAYS[draft.standing]}</p>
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
  const headingId = useId()
  // A week of the bike alone says no sport beside its sessions, as Planning's.
  const sayTheSport = week.by_sport.some((one) => one.sport !== 'bike')
  const figures = [
    { name: 'Target load', value: formatNumber(week.target_load) },
    { name: 'Set by', value: SET_BY_NAMES[week.set_by] },
    { name: 'Planned load', value: formatNumber(week.load) },
    { name: 'Time', value: formatHours(week.planned_seconds) },
  ]
  return (
    <section aria-labelledby={headingId}>
      <h4 id={headingId}>The week this makes</h4>
      <div role="group" aria-label="The week in numbers">
        <dl className={styles.draftFigures}>
          {figures.map(({ name, value }) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
      <ol aria-label="Days of the week" className={styles.draftDays}>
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
        <p key={one.day}>{leftOutSentence(one)}</p>
      ))}
    </section>
  )
}

/** The sessions as the server ordered them, by day then start, held by their day. */
function byDay(
  sessions: DraftSession[],
): { day: string; sessions: DraftSession[] }[] {
  const days: { day: string; sessions: DraftSession[] }[] = []
  for (const one of sessions) {
    const last = days.at(-1)
    if (last !== undefined && last.day === one.day) last.sessions.push(one)
    else days.push({ day: one.day, sessions: [one] })
  }
  return days
}

/** A session of the drafted week: what, when, how long and its load; a key session and a brick's leg in words. */
function DraftedSession({
  session,
  sayTheSport,
}: {
  session: DraftSession
  sayTheSport: boolean
}) {
  return (
    <li>
      <p className={styles.draftTitle}>{session.title}</p>
      <p className={styles.draftNumbers}>
        {sayTheSport && <span>{SESSION_SPORTS[session.sport]}</span>}
        {session.brick_kind !== null && (
          <span>
            Brick: {BRICK_NAMES[session.brick_kind].toLowerCase()}, leg{' '}
            {session.brick_leg} of {session.brick_legs}
          </span>
        )}
        <span>{session.start}</span>
        <span>{formatDuration(session.length_seconds)}</span>
        <span>Load {formatNumber(session.load)}</span>
      </p>
      {session.key && <p className={styles.draftKey}>Key session</p>}
    </li>
  )
}
