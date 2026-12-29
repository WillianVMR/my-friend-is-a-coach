import { useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { Link } from 'react-router'
import { applyChangesDraft } from '../../api/coach'
import { explain } from '../../api/explain'
import type { ShownChangesDraft } from '../../api/types'
import { summaryWords } from '../../pages/calendar/summaryWords'
import {
  Figures,
  Rules,
  Sessions,
  Zones,
} from '../../pages/planning/impactParts'
import { previewWords } from '../../pages/planning/previewWords'
import { weekWords } from '../../pages/planning/weekWords'
import { useWords } from '../../words/useLanguage'
import { frameWords } from '../frameWords'
import styles from './coach.module.css'
import {
  draftButtonWords,
  draftHeadingWords,
  draftStandingWords,
} from './draftWords'

type State =
  { phase: 'idle' } | { phase: 'sending' } | { phase: 'failed'; error: unknown }

/** What a draft of changes says of itself once it is no longer offered, by the name of its words. */
const CHANGES_DRAFT_SAYS = {
  used: 'changeUsed',
  replaced: 'replaced',
  past: 'weekChanged',
} as const

/**
 * A draft of changes to a generated week by the coach (step 9 of stage 4),
 * under the reply of its turn, drawn from the conversation as stored: the
 * coach's reason, then what the change does to the week, in the parts of
 * Planning's impact panel (`impactParts`), from the preview's two sides the
 * server stored with the draft; and what can be done with it now.
 *
 * Where it stands (`standing`) and whether its week has started
 * (`under_way`) are the server's, worked out at each read: this card judges
 * nothing, and every number is the server's, formatted. "Apply this change"
 * sends no body; the server reads the editor's commands from the stored
 * draft. A refusal is the server's sentence, through `explain`, and stays
 * until the next press, while the conversation and the plan are asked again.
 */
export function ChangesDraftCard({
  conversationId,
  draft,
  onLeave,
}: {
  conversationId: string
  draft: ShownChangesDraft
  /** The athlete follows the link to Planning. */
  onLeave: () => void
}) {
  const headings = useWords(draftHeadingWords)
  const standings = useWords(draftStandingWords)
  const buttons = useWords(draftButtonWords)
  const { whatChanges, applying } = useWords(previewWords)
  const { seeIt } = useWords(summaryWords)
  const { planning } = useWords(frameWords)
  const ofTheWeek = useWords(weekWords)
  const headingId = useId()
  const client = useQueryClient()
  const [state, setState] = useState<State>({ phase: 'idle' })

  // The refusal of the last press, in words, said once, as the card of a
  // draft of sessions says it: left out when it is the very sentence the card
  // now says of where the draft stands, and said in its place when it begins
  // with it.
  const standingSays =
    draft.standing === 'offered'
      ? null
      : standings[CHANGES_DRAFT_SAYS[draft.standing]]
  const said = state.phase === 'failed' ? explain(state.error) : null
  const refusal = said === standingSays ? null : said
  const saysStanding =
    standingSays !== null &&
    (refusal === null || !refusal.startsWith(standingSays))

  async function apply() {
    setState({ phase: 'sending' })
    try {
      await applyChangesDraft(client, conversationId, draft.id)
      setState({ phase: 'idle' })
    } catch (error) {
      setState({ phase: 'failed', error })
    }
  }

  const { before, after } = draft
  return (
    <article aria-labelledby={headingId} className={styles.draft}>
      <h3 id={headingId}>
        {headings.change(draft.week_start, draft.week_end)}
      </h3>
      {/* The server says whether the week has started; the card only says so. */}
      {draft.under_way && draft.standing === 'offered' && (
        <p>{standings.underWay}</p>
      )}
      <p>
        <span className={styles.draftName}>
          {ofTheWeek.briefLine(ofTheWeek.why)}
        </span>{' '}
        {draft.why}
      </p>
      {/* A used draft's week is on Planning, as stored: the link leads there. */}
      {draft.standing !== 'used' && (
        // Named and not headed: its parts have headings of their own.
        <section aria-label={whatChanges}>
          <Sessions before={before} after={after} saysAddedAndDeleted />
          <Figures before={before} after={after} />
          <Zones before={before} after={after} />
          <Rules
            before={before}
            after={after}
            applicable={draft.standing === 'offered'}
          />
        </section>
      )}
      {draft.standing === 'offered' && (
        <button
          type="button"
          className="button"
          disabled={state.phase === 'sending'}
          onClick={() => void apply()}
        >
          {state.phase === 'sending' ? applying : buttons.apply}
        </button>
      )}
      {saysStanding && <p>{standingSays}</p>}
      {draft.standing === 'used' && (
        <p>
          <Link to="/planning" onClick={onLeave}>
            {seeIt(planning)}
          </Link>
        </p>
      )}
      {refusal !== null && (
        <p role="alert" className={styles.problem}>
          {refusal}
        </p>
      )}
    </article>
  )
}
