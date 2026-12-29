import { useQueryClient } from '@tanstack/react-query'
import {
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
  type RefObject,
} from 'react'
import { activityKey } from '../../api/activities'
import {
  checkInKey,
  removeCheckIn,
  saveCheckIn,
  useCheckIn,
  type CheckIn as Said,
  type CheckInReason,
  type Feel,
  type RatingAnswer,
  type RatingGroup,
} from '../../api/checkIn'
import { explain } from '../../api/explain'
import { askPlanAgain } from '../../api/plan'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { wordsNow } from '../../words/catalog'
import { listOf } from '../../words/intl'
import { useWords } from '../../words/useLanguage'
import { useReturnFocus } from '../settings/returnFocus'
import styles from './activity.module.css'
import { HOW_IT_WENT } from './anchors'
import own from './checkIn.module.css'
import {
  checkInWords,
  effortWords,
  feelSaidWords,
  feelWords,
  reasonSaidWords,
  reasonWords,
} from './checkInWords'

/**
 * How the athlete says a workout went (spec 4.1): how hard it was, how it
 * felt, and why when it went badly.
 *
 * It is read by itself, so the rest of the page never waits for it. Whether
 * the workout is asked about, what the form offers and what an answer changes
 * are the server's. Give it the activity's id as its key: what is typed is
 * about one activity.
 */
export function CheckIn({ id }: { id: string }) {
  const words = useWords(checkInWords)
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const asked = useCheckIn(id)

  return (
    <section
      id={HOW_IT_WENT}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        {words.howItWent}
      </h2>
      {asked.isPending ? (
        <Pending />
      ) : asked.data === undefined ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : (
        <Standing id={id} checkIn={asked.data} heading={heading} />
      )}
    </section>
  )
}

/** What stands under the heading, by the server's state: the form, the answer or a sentence. */
function Standing({
  id,
  checkIn,
  heading,
}: {
  id: string
  checkIn: Said
  /** The section's heading: where the focus goes when nothing nearer is there. */
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const client = useQueryClient()
  const words = useWords(checkInWords)
  const openButton = useRef<HTMLButtonElement>(null)
  const saveButton = useRef<HTMLButtonElement>(null)
  const removeButton = useRef<HTMLButtonElement>(null)
  const [opened, setOpened] = useState(false)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const returnFocus = useReturnFocus(checkInKey(id), checkIn)
  const { state, rating } = checkIn

  /** Send one request, and show the check-in it answers with. */
  async function send(
    request: () => Promise<Said>,
    after: RefObject<HTMLElement | null>,
    pressed: RefObject<HTMLElement | null>,
  ) {
    setSending(true)
    setFailure(null)
    try {
      client.setQueryData(checkInKey(id), await request())
      setOpened(false)
      returnFocus(
        () => after.current,
        () => heading.current,
      )
    } catch (error) {
      setFailure(error)
      returnFocus(() => pressed.current)
    } finally {
      setSending(false)
      // A request that failed may still have been carried out. The card on the
      // Calendar asks for an answer or no longer does, and an effort can hold a
      // level a week's brief shows. Nothing planned has changed.
      void client.invalidateQueries({ queryKey: ['calendar'] })
      // Heat among the reasons marks the workout hot on its detail.
      void client.invalidateQueries({ queryKey: activityKey(id), exact: true })
      askPlanAgain(client)
    }
  }

  const open = () => {
    setOpened(true)
    setFailure(null)
  }
  const close = () => {
    setOpened(false)
    setFailure(null)
    returnFocus(() => openButton.current)
  }

  if (state === 'set_aside') {
    return <p className={own.line}>{checkIn.not_asked}</p>
  }
  const wrong = failure !== null && (
    <p role="alert" className={styles.failure}>
      {explain(failure)}
    </p>
  )
  if (state === 'asked' || opened) {
    return (
      <Form
        rating={rating}
        sending={sending}
        saveButton={saveButton}
        onSave={(answer) =>
          void send(
            () => saveCheckIn(id, { rating: answer }),
            openButton,
            saveButton,
          )
        }
        onCancel={state === 'asked' ? null : close}
      >
        {wrong}
      </Form>
    )
  }
  return (
    <>
      {rating.answer === null ? (
        <p className={own.quiet}>{words.noAnswer}</p>
      ) : (
        <Answered answer={rating.answer} highest={rating.effort_max} />
      )}
      {checkIn.changes !== null && (
        <p className={own.quiet}>{checkIn.changes}</p>
      )}
      <div className={styles.choices}>
        <button
          ref={openButton}
          type="button"
          className={styles.quiet}
          disabled={sending}
          onClick={open}
        >
          {state === 'given' ? words.change : words.answer}
        </button>
        {state === 'given' && (
          <button
            ref={removeButton}
            type="button"
            className={styles.quiet}
            disabled={sending}
            onClick={() =>
              void send(() => removeCheckIn(id), heading, removeButton)
            }
          >
            {words.remove}
          </button>
        )}
      </div>
      {wrong}
    </>
  )
}

/** The answer in a line, and its reasons in another when there are any. */
function Answered({
  answer: { effort, feel, reasons },
  highest,
}: {
  answer: RatingAnswer
  highest: number
}) {
  const words = useWords(checkInWords)
  const feels = useWords(feelSaidWords)
  const why = useWords(reasonSaidWords)
  return (
    <>
      <p className={own.answer}>
        {effort === null
          ? feel !== null && words.feelAlone(feels[feel])
          : feel === null
            ? words.effortAlone(effort, highest)
            : words.effortAndFeel(effort, highest, feels[feel])}
      </p>
      {reasons.length > 0 && (
        <p className={own.line}>
          {words.because(listOf(reasons.map((one) => why[one])))}
        </p>
      )}
    </>
  )
}

/** The word of an effort that has one. */
function wordOfEffort(effort: number): string | undefined {
  const words: Readonly<Record<number, string>> = wordsNow(effortWords)
  return words[effort]
}

/**
 * The questions, starting from the answer there is. It checks nothing but
 * that something is answered. Opened by a button, which is gone by then, it
 * takes the keyboard; one that stands open leaves it where it is.
 */
function Form({
  rating,
  sending,
  saveButton,
  onSave,
  onCancel,
  children,
}: {
  rating: RatingGroup
  sending: boolean
  saveButton: RefObject<HTMLButtonElement | null>
  onSave: (answer: RatingAnswer) => void
  /** Null for a form that nothing opened. */
  onCancel: (() => void) | null
  /** What went wrong, under the form. */
  children: ReactNode
}) {
  const words = useWords(checkInWords)
  const feelNames = useWords(feelWords)
  const reasonNames = useWords(reasonWords)
  const name = useId()
  const form = useRef<HTMLFormElement>(null)
  const [effort, setEffort] = useState<number | null>(
    rating.answer?.effort ?? null,
  )
  const [feel, setFeel] = useState<Feel | null>(rating.answer?.feel ?? null)
  const [reasons, setReasons] = useState<CheckInReason[]>(
    rating.answer?.reasons ?? [],
  )
  const [wasOpened] = useState(onCancel !== null)
  useEffect(() => {
    if (wasOpened) form.current?.focus()
  }, [wasOpened])

  const asksWhy =
    rating.reason_at_once ||
    (feel !== null && rating.reason_after.includes(feel))
  const nothing = effort === null && feel === null
  const efforts = Array.from(
    { length: rating.effort_max - rating.effort_min + 1 },
    (_, index) => rating.effort_min + index,
  )

  const tick = (reason: CheckInReason, on: boolean) =>
    // In the order the server gives them, whatever the order of the ticks.
    setReasons((before) =>
      rating.reasons.filter((one) =>
        one === reason ? on : before.includes(one),
      ),
    )

  function save(event: FormEvent) {
    event.preventDefault()
    if (nothing || sending) return
    onSave({ effort, feel, reasons: asksWhy ? reasons : [] })
  }

  return (
    <form
      ref={form}
      aria-label={words.howItWent}
      tabIndex={-1}
      className={own.form}
      onSubmit={save}
    >
      <fieldset className={own.question}>
        <legend>{words.effort}</legend>
        <div className={own.efforts}>
          {efforts.map((one) => {
            const word = wordOfEffort(one)
            return (
              <label key={one} className={own.option}>
                <input
                  type="radio"
                  name={`${name} effort`}
                  aria-label={
                    word === undefined
                      ? String(one)
                      : words.effortNamed(one, word)
                  }
                  checked={effort === one}
                  onChange={() => setEffort(one)}
                />
                <span>{one}</span>
              </label>
            )
          })}
        </div>
        {/* Each word is in its number's own name too. */}
        <ul className={own.anchors} aria-hidden="true">
          {efforts.map((one) => {
            const word = wordOfEffort(one)
            return (
              word !== undefined && (
                <li key={one}>
                  <b>{one}</b> {word}
                </li>
              )
            )
          })}
        </ul>
      </fieldset>
      <fieldset className={own.question}>
        <legend>{words.howItFelt}</legend>
        <div className={own.options}>
          {rating.feels.map((one) => (
            <label key={one} className={own.option}>
              <input
                type="radio"
                name={`${name} feel`}
                checked={feel === one}
                onChange={() => setFeel(one)}
              />
              <span>{feelNames[one]}</span>
            </label>
          ))}
        </div>
      </fieldset>
      {asksWhy && (
        <fieldset className={own.question}>
          <legend>{words.why}</legend>
          <div className={own.options}>
            {rating.reasons.map((one) => (
              <label key={one} className={own.option}>
                <input
                  type="checkbox"
                  checked={reasons.includes(one)}
                  onChange={(event) => tick(one, event.target.checked)}
                />
                <span>{reasonNames[one]}</span>
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <div className={styles.choices}>
        <button
          ref={saveButton}
          type="submit"
          className="button"
          disabled={nothing || sending}
        >
          {words.save}
        </button>
        {onCancel !== null && (
          <button
            type="button"
            className={styles.quiet}
            disabled={sending}
            onClick={onCancel}
          >
            {words.cancel}
          </button>
        )}
      </div>
      {children}
    </form>
  )
}
