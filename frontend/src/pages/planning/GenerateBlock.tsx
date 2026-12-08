import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router'
import { explain } from '../../api/explain'
import { ApiError } from '../../api/http'
import { askPlanAgain, generatePlan, showGenerated } from '../../api/plan'
import type { NextWeek, Plan } from '../../api/types'
import { formatDay } from '../../format'
import { WHERE } from '../settings/sections'
import { type BriefDraft, briefOf, held } from './briefDraft'
import { BriefPart } from './BriefPart'
import styles from './planning.module.css'

type State =
  | { phase: 'idle' }
  | { phase: 'asking' }
  | { phase: 'sending' }
  | { phase: 'failed'; error: unknown }

/**
 * Which week Generate makes, and either what still stands in its way, each
 * in the server's sentence, or the button that makes it.
 *
 * Generate sends the Monday of `next`, the week the server said it makes. A
 * week already planned is replaced only after the question in place is
 * answered "Replace it". A refusal is the server's one sentence, through
 * `explain`; it stays until the next attempt, while the plan is asked again
 * so that the block names the week Generate makes now. `onGenerated` is told
 * once the answer is on the screen, with the Monday of the week the answer's
 * plan generated, as the server gave it.
 *
 * Above the button stands the week's brief (the week brief, stage 3): what it
 * sets goes with Generate, and with "Replace it" after the question. A brief
 * refused is a 422 with the server's sentence, which does not ask the plan
 * again; after a week is generated the brief closes, every group off.
 */
export function GenerateBlock({
  plan,
  next,
  onGenerated,
}: {
  plan: Plan
  next: NextWeek
  onGenerated: (weekStart: string | null) => void
}) {
  const headingId = useId()
  const client = useQueryClient()
  const button = useRef<HTMLButtonElement>(null)
  const [state, setState] = useState<State>({ phase: 'idle' })
  // The brief, open or not, for the week it was opened for: once the server
  // names another week, the part is closed again.
  const [brief, setBrief] = useState<{
    week: string
    draft: BriefDraft | null
  } | null>(null)
  const opened = brief?.week === next.week_start ? brief : null
  const week = `the week of ${formatDay(next.week_start)} to ${formatDay(next.week_end)}`
  const onDraft = useCallback(
    (draft: BriefDraft) => setBrief({ week: next.week_start, draft }),
    [next.week_start],
  )
  const waits = opened?.draft != null && held(opened.draft)

  async function generate(replace: boolean) {
    setState({ phase: 'sending' })
    try {
      // The Monday the server gave, never a day worked out here, and the
      // brief as set; none while every group is off.
      const sent = opened?.draft == null ? null : briefOf(opened.draft)
      const now = await generatePlan(next.week_start, replace, sent)
      showGenerated(client, now)
      setState({ phase: 'idle' })
      setBrief(null)
      onGenerated(now.plan?.week_start ?? null)
    } catch (error) {
      setState({ phase: 'failed', error })
      // A refusal may say the week has moved on: the plan asked again names
      // the week Generate makes now. Not after any other failure, whose
      // asking again could only turn the page into its error state.
      if (error instanceof ApiError && error.status === 409) {
        askPlanAgain(client)
      }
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
          <BriefPart
            plan={plan}
            next={next}
            open={opened !== null}
            draft={opened?.draft ?? null}
            onOpen={() => setBrief({ week: next.week_start, draft: null })}
            onClose={() => setBrief(null)}
            onDraft={onDraft}
          />
          {state.phase === 'asking' ? (
            <ReplaceQuestion
              week={week}
              edited={next.edited}
              onReplace={() => void generate(true)}
              onKeep={keep}
            />
          ) : (
            <button
              ref={button}
              type="button"
              className={`button ${styles.generate}`}
              disabled={state.phase === 'sending' || waits}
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
  edited,
  onReplace,
  onKeep,
}: {
  week: string
  /** The week was changed by hand, as GET /plan says (`next.edited`). */
  edited: boolean
  onReplace: () => void
  onKeep: () => void
}) {
  const questionId = useId()
  const publishedId = useId()
  const editedId = useId()
  const group = useRef<HTMLDivElement>(null)
  useEffect(() => group.current?.focus(), [])

  return (
    <div
      ref={group}
      role="group"
      aria-labelledby={questionId}
      aria-describedby={edited ? `${editedId} ${publishedId}` : publishedId}
      tabIndex={-1}
      className={styles.question}
    >
      <p id={questionId}>
        Replace {week}? The week planned now stays on record and is no longer
        shown.
      </p>
      {/*
       * Decided by the athlete on 2026-12-08 (step 12 of stage 3): the
       * question says when the week holds changes made by hand, and that
       * replacing it drops them. Whether it does is the server's.
       */}
      {edited && (
        <p id={editedId}>
          This week holds changes made by hand. Replacing it drops them.
        </p>
      )}
      {/*
       * Decided by the athlete on 2026-12-04 (step 13 of stage 2): a replaced
       * week's events are removed at the next Publish, and the question says
       * so. Always said: the screen does not look up whether it was published.
       */}
      <p id={publishedId}>
        If this week was published, its events are removed from Intervals.icu at
        the next Publish.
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
