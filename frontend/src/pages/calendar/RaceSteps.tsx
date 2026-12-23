import { useId } from 'react'
import type { RaceRepeat, RaceStep } from '../../api/raceDay'
import { formatDuration } from '../../format'
import { useWords } from '../../words/useLanguage'
import own from './planned.module.css'
import { raceDayWords } from './raceDayWords'
import { powerOf, rangeOf, shareOf } from './raceWords'
import { sharedCalendarWords, stepKindWords } from './sharedCalendarWords'

/**
 * A warm-up's steps, as the page of a planned session shows a session's: a
 * list, a repeat an item that holds its own list under its count.
 */
export function RaceSteps({ steps }: { steps: (RaceStep | RaceRepeat)[] }) {
  const shared = useWords(sharedCalendarWords)
  return (
    <ol aria-label={shared.steps} className={own.steps}>
      {steps.map((item, index) =>
        'count' in item ? (
          <Repeat key={index} repeat={item} />
        ) : (
          <Step key={index} step={item} />
        ),
      )}
    </ol>
  )
}

/** One step: its kind, its length, its range, what the range comes from, and a ride's power beside it. */
function Step({ step }: { step: RaceStep }) {
  const words = useWords(raceDayWords)
  const kinds = useWords(stepKindWords)
  const range = rangeOf(step.target)
  const power = powerOf(step.target)
  return (
    <li className={own.step}>
      <span className={own.kind}>{kinds[step.kind]}</span>
      {' · '}
      {formatDuration(step.seconds)}
      {range !== null && (
        <>
          {' · '}
          <span className={own.whole}>{range}</span>
        </>
      )}
      {' · '}
      <span className={own.share}>{shareOf(step.target)}</span>
      {power !== null && (
        <>
          {' · '}
          <span className={own.share}>{words.power(power)}</span>
        </>
      )}
    </li>
  )
}

function Repeat({ repeat }: { repeat: RaceRepeat }) {
  const countId = useId()
  return (
    <li className={own.repeat}>
      <p id={countId} className={own.count}>
        {repeat.count} ×
      </p>
      <ol aria-labelledby={countId} className={own.steps}>
        {repeat.steps.map((step, index) => (
          <Step key={index} step={step} />
        ))}
      </ol>
    </li>
  )
}
