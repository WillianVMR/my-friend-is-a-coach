import { Fragment } from 'react'
import type { ShownAbout, ShownMessage } from '../../api/types'
import { SentChips } from './AboutChips'
import { ChangesDraftCard } from './ChangesDraftCard'
import styles from './coach.module.css'
import { DraftCard } from './DraftCard'
import { PlainText } from './PlainText'
import { SessionsDraftCard } from './SessionsDraftCard'
import { turnsOf, type LiveTurn, type Notice } from './useTurn'

/**
 * A conversation's messages, turn by turn, as the server stored them; and the
 * turn running now, as it arrives, in the place of its stored part.
 */
export function Messages({
  conversationId,
  messages,
  live,
  liveAbout,
  notice,
  onTryAgain,
  onLeave,
}: {
  /** The conversation shown; null while the first turn starts it. */
  conversationId: string | null
  messages: ShownMessage[]
  /** The turn running in this conversation, if one is. */
  live: LiveTurn | null
  /** The workouts the message of the running turn points at, as its chips show them. */
  liveAbout: ShownAbout[]
  /** A sentence about how this conversation's last stored turn ended, if the server holds none. */
  notice: Notice | null
  onTryAgain: (message: ShownMessage) => void
  /** The athlete follows a link of a draft's card or of a chip to another screen. */
  onLeave: () => void
}) {
  // A turn sent again ("Try again") is stored already: while it runs, what
  // arrives stands for it, since the server sends its stored text first.
  const cut = live
    ? messages.findIndex((message) => message.client_id === live.said.client_id)
    : -1
  const turns = turnsOf(cut < 0 ? messages : messages.slice(0, cut))

  return (
    <div className={styles.messages}>
      {turns.map(({ athlete, replies }) => {
        const sentence =
          athlete.ended?.sentence ??
          (notice !== null && notice.clientId === athlete.client_id
            ? notice.sentence
            : null)
        return (
          <div key={athlete.id} className={styles.turn}>
            <AthleteMessage
              text={athlete.text}
              about={athlete.about}
              onLeave={onLeave}
            />
            {replies.map((reply) => (
              <Fragment key={reply.id}>
                <Reply
                  text={reply.text}
                  tools={reply.tools}
                  unsupported={reply.unsupported_numbers}
                />
                {/*
                 * The drafts of the turn, on its last coach message, as the
                 * server stored them: never from the stream, so a turn that
                 * runs shows none (step C3 of the coach).
                 */}
                {conversationId !== null &&
                  reply.drafts.map((draft) => (
                    <DraftCard
                      key={draft.id}
                      conversationId={conversationId}
                      draft={draft}
                      onLeave={onLeave}
                    />
                  ))}
                {/* And the drafts of sessions of the turn, beside them (step C4 of the coach). */}
                {conversationId !== null &&
                  reply.sessions_drafts.map((draft) => (
                    <SessionsDraftCard
                      key={draft.id}
                      conversationId={conversationId}
                      draft={draft}
                      onLeave={onLeave}
                    />
                  ))}
                {/* And the drafts of changes of the turn, beside them (step 9 of stage 4). */}
                {conversationId !== null &&
                  reply.changes_drafts.map((draft) => (
                    <ChangesDraftCard
                      key={draft.id}
                      conversationId={conversationId}
                      draft={draft}
                      onLeave={onLeave}
                    />
                  ))}
              </Fragment>
            ))}
            {sentence !== null && <p className={styles.ended}>{sentence}</p>}
            {athlete.ended === null && live === null && (
              <button
                type="button"
                className={styles.quiet}
                onClick={() => onTryAgain(athlete)}
              >
                Try again
              </button>
            )}
          </div>
        )
      })}
      {live !== null && (
        <div className={styles.turn}>
          <AthleteMessage
            text={live.said.text}
            about={liveAbout}
            onLeave={onLeave}
          />
          {live.replies.map((reply, index) => (
            <Reply
              key={index}
              text={reply.text}
              tools={reply.tools}
              unsupported={[]}
            />
          ))}
        </div>
      )}
    </div>
  )
}

function AthleteMessage({
  text,
  about,
  onLeave,
}: {
  text: string
  about: ShownAbout[]
  onLeave: () => void
}) {
  return (
    <div className={styles.athlete}>
      <span className={styles.hidden}>You: </span>
      {text}
      <SentChips about={about} onLeave={onLeave} />
    </div>
  )
}

function Reply({
  text,
  tools,
  unsupported,
}: {
  text: string
  tools: string[]
  unsupported: string[]
}) {
  return (
    <div className={styles.reply}>
      <span className={styles.hidden}>The coach: </span>
      <PlainText text={text} />
      {tools.length > 0 && (
        <ul aria-label="What the coach read" className={styles.tools}>
          {tools.map((label, index) => (
            <li key={index}>{label}</li>
          ))}
        </ul>
      )}
      {unsupported.length > 0 && (
        <p className={styles.warning}>{warningOf(unsupported)}</p>
      )}
    </div>
  )
}

/** The warning under a reply with numbers nothing the application gave supports (spec 15.4). */
function warningOf(numbers: string[]): string {
  const listed = numbers.join(', ')
  return numbers.length === 1
    ? `The application did not give this number: ${listed}. Check it before you rely on it.`
    : `The application did not give these numbers: ${listed}. Check them before you rely on them.`
}
