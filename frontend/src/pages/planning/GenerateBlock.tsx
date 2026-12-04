import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router'
import { explain } from '../../api/explain'
import { generatePlan, showGenerated } from '../../api/plan'
import type { MissingCase, NextWeek, Plan } from '../../api/types'
import { formatDay } from '../../format'
import type { SectionId } from '../settings/sections'
import styles from './planning.module.css'

/** The section of Settings where each thing that is missing is put right. */
const WHERE: Record<MissingCase, SectionId> = {
  stale_sync: 'intervals',
  no_ftp: 'thresholds',
  no_lthr: 'thresholds',
  no_window: 'availability',
  no_methodology: 'methodology',
}

type State =
  | { phase: 'idle' }
  | { phase: 'asking' }
  | { phase: 'sending' }
  | { phase: 'failed'; error: unknown }

/**
 * Which week Generate makes, and either what still stands in its way, each
 * in the server's sentence, or the button that makes it.
 *
 * A week already planned is replaced only after the question in place is
 * answered "Replace it". A refusal is the server's one sentence, through
 * `explain`. `onGenerated` is told once the answer is on the screen.
 */
export function GenerateBlock({
  plan,
  next,
  onGenerated,
}: {
  plan: Plan
  next: NextWeek
  onGenerated: () => void
}) {
  const headingId = useId()
  const client = useQueryClient()
  const button = useRef<HTMLButtonElement>(null)
  const [state, setState] = useState<State>({ phase: 'idle' })
  const week = `the week of ${formatDay(next.week_start)} to ${formatDay(next.week_end)}`

  async function generate(replace: boolean) {
    setState({ phase: 'sending' })
    try {
      const now = await generatePlan(replace)
      showGenerated(client, now)
      setState({ phase: 'idle' })
      onGenerated()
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
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        Generate
      </h2>
      <p className={styles.says}>Generate makes {week}.</p>
      {plan.missing.length > 0 ? (
        <>
          <p className={styles.says}>Before a week can be generated:</p>
          <ul className={styles.missing}>
            {plan.missing.map((one) => (
              <li key={one.case}>
                <Link to={`/settings#${WHERE[one.case]}`}>{one.sentence}</Link>
              </li>
            ))}
          </ul>
        </>
      ) : (
        <>
          {next.planned && (
            <p className={styles.says}>That week is already planned.</p>
          )}
          {state.phase === 'asking' ? (
            <ReplaceQuestion
              week={week}
              onReplace={() => void generate(true)}
              onKeep={keep}
            />
          ) : (
            <button
              ref={button}
              type="button"
              className={`button ${styles.generate}`}
              disabled={state.phase === 'sending'}
              onClick={() =>
                next.planned
                  ? setState({ phase: 'asking' })
                  : void generate(false)
              }
            >
              {state.phase === 'sending'
                ? 'Generating…'
                : next.planned
                  ? 'Generate again'
                  : 'Generate'}
            </button>
          )}
          {state.phase === 'failed' && (
            <p role="alert" className={styles.failure}>
              {explain(state.error)}
            </p>
          )}
        </>
      )}
    </section>
  )
}

/**
 * Whether to replace the week planned. It takes the keyboard when it appears,
 * so a keyboard is at the question and a screen reader says it.
 */
function ReplaceQuestion({
  week,
  onReplace,
  onKeep,
}: {
  week: string
  onReplace: () => void
  onKeep: () => void
}) {
  const questionId = useId()
  const group = useRef<HTMLDivElement>(null)
  useEffect(() => group.current?.focus(), [])

  return (
    <div
      ref={group}
      role="group"
      aria-labelledby={questionId}
      tabIndex={-1}
      className={styles.question}
    >
      <p id={questionId}>
        Replace {week}? The week planned now stays on record and is no longer
        shown.
      </p>
      <div className={styles.questionButtons}>
        <button type="button" className="button" onClick={onReplace}>
          Replace it
        </button>
        <button type="button" className={styles.quiet} onClick={onKeep}>
          Keep it
        </button>
      </div>
    </div>
  )
}
