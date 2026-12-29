import { useQueryClient } from '@tanstack/react-query'
import { useId, useRef, useState, type FormEvent, type RefObject } from 'react'
import { useParams } from 'react-router'
import { activityKey, type ActivityDetail } from '../../api/activities'
import {
  saveConditions,
  type ActivityConditions,
  type ConditionMark,
  type SaidConditions,
} from '../../api/conditions'
import { explain } from '../../api/explain'
import { askMarksAgain } from '../../api/stats'
import { formatDegrees, formatMetres } from '../../format'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { useReturnFocus } from '../settings/returnFocus'
import styles from './activity.module.css'
import own from './conditions.module.css'
import { conditionsWords } from './conditionsWords'

/**
 * The conditions of a workout (spec 4.1): its temperature and whose it is, its
 * mean altitude, and the athlete's word on them.
 *
 * Which temperature is shown, what marks the workout and what the hand removed
 * are the server's. A copy set aside takes no mark, so it shows what was
 * recorded alone. Give it the activity's id in its key: what is typed is about
 * one activity.
 */
export function Conditions({ activity }: { activity: ActivityDetail }) {
  const words = useWords(conditionsWords)
  const headingId = useId()
  const { conditions, counts } = activity

  const recorded =
    conditions.temperature_c !== null || conditions.altitude_m !== null
  if (!counts && !recorded) return null

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        {words.conditions}
      </h2>
      {recorded && <Recorded conditions={conditions} />}
      {counts && <Hand activity={activity} />}
    </section>
  )
}

/** The temperature and the altitude in one line, each only when there is one. */
function Recorded({ conditions }: { conditions: ActivityConditions }) {
  const words = useWords(conditionsWords)
  const { temperature_source: source, altitude_m: altitude } = conditions
  const temperature = temperatureLine(conditions)
  return (
    <>
      <p className={own.line}>
        {temperature !== null && <span>{temperature}</span>}{' '}
        {altitude !== null && (
          <span>{words.meanAltitude(formatMetres(altitude))}</span>
        )}
      </p>
      {source === 'device' && <p className={own.hint}>{words.deviceWarmth}</p>}
    </>
  )
}

/** The temperature with whose it is, by the server's source; null without one. */
function temperatureLine({
  temperature_c: celsius,
  temperature_source: source,
}: ActivityConditions): string | null {
  if (celsius === null || source === null) return null
  const words = wordsNow(conditionsWords)
  const say = {
    typed: words.asTyped,
    weather: words.byWeather,
    device: words.byDevice,
  }[source]
  return say(formatDegrees(celsius))
}

/** The two marks and the temperature the athlete measured: what the hand says. */
function Hand({ activity }: { activity: ActivityDetail }) {
  const words = useWords(conditionsWords)
  const client = useQueryClient()
  // The page keeps the detail under the id in its address.
  const { id = activity.id } = useParams()
  const fieldId = useId()
  const hotButton = useRef<HTMLButtonElement>(null)
  const altitudeButton = useRef<HTMLButtonElement>(null)
  const field = useRef<HTMLInputElement>(null)
  const saveButton = useRef<HTMLButtonElement>(null)
  const removeButton = useRef<HTMLButtonElement>(null)
  // What stands in the field once it was typed in; null shows what is kept.
  const [typed, setTyped] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const returnFocus = useReturnFocus(activityKey(id), activity)
  const { hot, at_altitude: atAltitude, said } = activity.conditions

  /** Send the whole of what is said, one value changed, and show the answer. */
  async function send(
    change: Partial<SaidConditions>,
    pressed: RefObject<HTMLElement | null>,
  ) {
    setSending(true)
    setFailure(null)
    try {
      const conditions = await saveConditions(activity.id, {
        ...said,
        ...change,
      })
      client.setQueryData<ActivityDetail>(
        activityKey(id),
        (kept) => kept && { ...kept, conditions },
      )
      askMarksAgain(client)
      if ('temperature_c' in change) setTyped(null)
    } catch (error) {
      setFailure(error)
    } finally {
      setSending(false)
      // A button that took back the temperature is gone: the field is there.
      returnFocus(
        () => pressed.current,
        () => field.current,
      )
    }
  }

  function save(event: FormEvent) {
    event.preventDefault()
    const inTheField = field.current?.value ?? ''
    void send(
      { temperature_c: inTheField === '' ? null : Number(inTheField) },
      saveButton,
    )
  }

  return (
    <>
      <div className={own.marks}>
        <Mark
          mark={hot}
          sentence={sentenceOfHot(hot)}
          act={hot.marked ? words.removeHot : words.markHot}
          button={hotButton}
          sending={sending}
          onPress={() => void send({ hot: !hot.marked }, hotButton)}
        />
        <Mark
          mark={atAltitude}
          sentence={sentenceOfAltitude(atAltitude)}
          act={atAltitude.marked ? words.removeAltitude : words.markAltitude}
          button={altitudeButton}
          sending={sending}
          onPress={() =>
            void send({ at_altitude: !atAltitude.marked }, altitudeButton)
          }
        />
      </div>
      {/* The server says whether a temperature can be, in its own sentence, so
          no limit stands on the field. The browser alone holds back a text it
          cannot read as a number, which would go as an empty field. */}
      <form className={own.form} onSubmit={save}>
        <label htmlFor={fieldId}>{words.youMeasured}</label>
        <input
          ref={field}
          id={fieldId}
          className={own.input}
          type="number"
          step="any"
          value={
            typed ??
            (said.temperature_c === null ? '' : String(said.temperature_c))
          }
          onChange={(event) => setTyped(event.target.value)}
        />
        <div className={styles.choices}>
          <button
            ref={saveButton}
            type="submit"
            className="button"
            disabled={sending}
          >
            {words.save}
          </button>
          {said.temperature_c !== null && (
            <button
              ref={removeButton}
              type="button"
              className={styles.quiet}
              disabled={sending}
              onClick={() => void send({ temperature_c: null }, removeButton)}
            >
              {words.removeTemperature}
            </button>
          )}
        </div>
      </form>
      {failure !== null && (
        <p role="alert" className={styles.failure}>
          {explain(failure)}
        </p>
      )}
      <p className={own.hint}>{words.changesNothing}</p>
    </>
  )
}

/** One mark: what put it there or that the hand removed it, and the button that turns it. */
function Mark({
  mark,
  sentence,
  act,
  button,
  sending,
  onPress,
}: {
  mark: ConditionMark
  /** Null for a mark that is not there and was not removed. */
  sentence: string | null
  act: string
  button: RefObject<HTMLButtonElement | null>
  sending: boolean
  onPress: () => void
}) {
  return (
    <div className={own.mark}>
      {sentence !== null && (
        <p className={mark.marked ? own.marked : undefined}>{sentence}</p>
      )}
      <button
        ref={button}
        type="button"
        className={styles.quiet}
        disabled={sending}
        onClick={onPress}
      >
        {act}
      </button>
    </div>
  )
}

function sentenceOfHot({ by, removed }: ConditionMark): string | null {
  const words = wordsNow(conditionsWords)
  if (by === 'hand') return words.hotByHand
  if (by === 'check_in') return words.hotByCheckIn
  if (by === 'number') return words.hotByNumber
  return removed ? words.hotRemoved : null
}

/** A check-in says nothing of altitude: the hand marks it, or the athlete's number. */
function sentenceOfAltitude({ by, removed }: ConditionMark): string | null {
  const words = wordsNow(conditionsWords)
  if (by === 'hand') return words.altitudeByHand
  if (by === 'number') return words.altitudeByNumber
  return removed ? words.altitudeRemoved : null
}
