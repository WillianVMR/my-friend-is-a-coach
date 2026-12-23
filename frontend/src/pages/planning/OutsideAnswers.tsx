import { useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { explain } from '../../api/explain'
import {
  answerOutside,
  askAgainAfterOutside,
  type DriftAnswer,
  type SessionOutside,
} from '../../api/publish'
import { useWords } from '../../words/useLanguage'
import type { ReturnFocus } from './answerFocus'
import { outsideAnswerWords } from './outsideAnswerWords'
import { outsideSentence } from './words'
import styles from './planning.module.css'

/** What the athlete answered so far: the entry of its words. */
const ANSWERED = {
  acknowledged: 'acknowledgedGiven',
  overwrite: 'overwriteGiven',
} as const satisfies Record<DriftAnswer, string>

type State =
  { phase: 'idle' } | { phase: 'sending' } | { phase: 'failed'; error: unknown }

/**
 * A session edited outside and the athlete's two answers (spec 14.4 and 5.5,
 * decided by the athlete on 2026-12-09, step 21 of stage 3): what the check
 * found in one sentence, what was answered so far, and the buttons "Overwrite
 * at the next publish" and "Acknowledge". Planning's Publish block shows it
 * for each session of its list, and the page of a planned session for its
 * own.
 *
 * Everything is the server's: what was found, what differs, the answer, and
 * whether an answer is taken (`takesAnswer`): a session a publish no longer
 * sends keeps its sentence and what was answered, and shows neither button.
 * The button of the answer already given is not shown. One request at a time; a refusal is
 * `explain`'s sentence in an alert. After an answer, answered or failed, what
 * shows the mark and the list is asked again (`askAgainAfterOutside`). The
 * pressed button may be gone then, so the focus goes where `returnFocus`,
 * the caller's `useAnswerFocus`, puts it once the answer is shown: the other
 * button, else the sentence. The places are found by the session's id, since
 * a session acknowledged moves to another list of the Publish block.
 */
export function OutsideAnswers({
  id,
  outside,
  takesAnswer,
  returnFocus,
}: {
  id: string
  outside: Pick<SessionOutside, 'kind' | 'fields' | 'answer'>
  takesAnswer: boolean
  returnFocus: ReturnFocus
}) {
  const words = useWords(outsideAnswerWords)
  const client = useQueryClient()
  const sentenceId = useId()
  const [state, setState] = useState<State>({ phase: 'idle' })
  const sending = state.phase === 'sending'

  async function answer(given: DriftAnswer) {
    setState({ phase: 'sending' })
    let next: State = { phase: 'idle' }
    try {
      await answerOutside(id, given)
    } catch (error) {
      next = { phase: 'failed', error }
    }
    // After a refusal too: the answer may have landed, and only the stored
    // state says what is true.
    await askAgainAfterOutside(client)
    const here = () => document.querySelector(`[data-outside="${id}"]`)
    returnFocus(
      () => here()?.querySelector<HTMLElement>('button:not(:disabled)') ?? null,
      () =>
        here()?.querySelector<HTMLElement>('[data-outside-sentence]') ?? null,
    )
    setState(next)
  }

  return (
    <div data-outside={id} className={styles.outside}>
      <p
        id={sentenceId}
        data-outside-sentence
        tabIndex={-1}
        className={styles.says}
      >
        {outsideSentence(outside)}
      </p>
      {outside.answer !== null && (
        <p className={styles.says}>{words[ANSWERED[outside.answer]]}</p>
      )}
      {takesAnswer && (
        <div className={styles.actionButtons}>
          {outside.answer !== 'overwrite' && (
            <button
              type="button"
              className={styles.action}
              aria-describedby={sentenceId}
              disabled={sending}
              onClick={() => void answer('overwrite')}
            >
              {words.overwrite}
            </button>
          )}
          {outside.answer !== 'acknowledged' && (
            <button
              type="button"
              className={styles.action}
              aria-describedby={sentenceId}
              disabled={sending}
              onClick={() => void answer('acknowledged')}
            >
              {words.acknowledge}
            </button>
          )}
        </div>
      )}
      {state.phase === 'failed' && (
        <p role="alert" className={styles.failure}>
          {explain(state.error)}
        </p>
      )}
    </div>
  )
}
