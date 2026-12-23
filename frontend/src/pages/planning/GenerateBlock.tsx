import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router'
import {
  askReportAgain,
  runAdaptation,
  useAdaptationPlanning,
} from '../../api/adaptation'
import { explain } from '../../api/explain'
import { ApiError } from '../../api/http'
import { askPlanAgain, generatePlan, showGenerated } from '../../api/plan'
import type { NextWeek, Plan } from '../../api/types'
import { frameWords } from '../../layout/frameWords'
import { useWords } from '../../words/useLanguage'
import { type SectionId, WHERE } from '../settings/sections'
import { type BriefDraft, briefOf, held } from './briefDraft'
import { BriefPart } from './BriefPart'
import { generateButtonWords, generateWords } from './generateWords'
import styles from './planning.module.css'
import { SECTIONS, sectionName } from './sections'
import { ReplaceQuestion } from './ReplaceQuestion'

type State =
  | { phase: 'idle' }
  | { phase: 'asking' }
  | { phase: 'sending' }
  | { phase: 'failed'; error: unknown }
  // The report was written again at the press and is not the one shown.
  | { phase: 'changed' }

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
 *
 * When the weekly report above says its next week is the one Generate makes
 * now (`generates`, stage 4 step 7), the button reads "Generate from the
 * report". Pressed, with the brief or without, it first writes the report
 * again, then sends Generate the id of the report shown. When that run
 * stored a newer report, the block above is asked again and shows it, one
 * sentence says the report changed, and nothing is generated until the
 * button is pressed again. Otherwise Generate sends no report.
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
  const words = useWords(generateWords)
  const buttonWords = useWords(generateButtonWords)
  const { settings } = useWords(frameWords)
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
  const onDraft = useCallback(
    (draft: BriefDraft) => setBrief({ week: next.week_start, draft }),
    [next.week_start],
  )
  const waits = opened?.draft != null && held(opened.draft)
  // The report shown, when Generate makes the week after it now: the
  // server's case, for the Monday the plan names (both the server's).
  const reported = useAdaptationPlanning().data
  const fromReport =
    reported?.report != null &&
    reported.next?.case === 'generates' &&
    reported.report.next_week === next.week_start
      ? reported.report
      : null
  // What the button reads while nothing is being sent.
  const buttonReads =
    fromReport !== null
      ? buttonWords.fromReport
      : next.planned
        ? buttonWords.again
        : buttonWords.first

  async function generate(replace: boolean) {
    setState({ phase: 'sending' })
    try {
      // The Monday the server gave, never a day worked out here, and the
      // brief as set; none while every group is off.
      const sent = opened?.draft == null ? null : briefOf(opened.draft)
      if (fromReport !== null) {
        // The report written again first: a newer one is shown, not sent.
        const run = await runAdaptation()
        if (run.report.id !== fromReport.id) {
          askReportAgain(client)
          setState({ phase: 'changed' })
          return
        }
      }
      const now = await generatePlan(
        next.week_start,
        replace,
        sent,
        fromReport?.id ?? null,
      )
      showGenerated(client, now)
      // The report's next week is now made from it.
      if (fromReport !== null) askReportAgain(client)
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
        askReportAgain(client)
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
    <section
      id={SECTIONS.generate.id}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('generate')}
      </h2>
      <p className={styles.says}>
        {words.makes(next.week_start, next.week_end)}
      </p>
      {/* The server's warning; Generate is not held by it. Set apart with room
          above and below, before what the block says next. */}
      {plan.not_meant_for_goal !== null && (
        <p className={styles.warnings}>
          {words.notMeantForGoal(
            plan.not_meant_for_goal,
            <Link to={`/settings#${'goal' satisfies SectionId}`}>
              {words.changeGoal(settings)}
            </Link>,
          )}
        </p>
      )}
      {plan.missing.length > 0 ? (
        <>
          <p className={styles.says}>{words.before}</p>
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
            <p className={styles.says}>{words.alreadyPlanned}</p>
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
              weekStart={next.week_start}
              weekEnd={next.week_end}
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
              {state.phase === 'sending' ? buttonWords.sending : buttonReads}
            </button>
          )}
          {state.phase === 'failed' && (
            <p role="alert" className={styles.failure}>
              {explain(state.error)}
            </p>
          )}
          {state.phase === 'changed' && (
            <p role="alert" className={styles.failure}>
              {words.reportChanged(buttonReads)}
            </p>
          )}
        </>
      )}
    </section>
  )
}
