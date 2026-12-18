import { useId } from 'react'
import type { RaceRepeat, RaceStep, RaceStepKind } from '../../api/raceDay'
import { formatDuration } from '../../format'
import own from './planned.module.css'
import { powerOf, rangeOf, shareOf } from './raceWords'

/** What a step of a warm-up is for, in words: the screen's, not the server's. */
const KIND_WORDS: Record<RaceStepKind, string> = {
  warmup: 'Warm-up',
  work: 'Work',
  recovery: 'Recovery',
}

/**
 * A warm-up's steps, as the page of a planned session shows a session's: a
 * list, a repeat an item that holds its own list under its count.
 */
export function RaceSteps({ steps }: { steps: (RaceStep | RaceRepeat)[] }) {
  return (
    <ol aria-label="Steps" className={own.steps}>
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
  const range = rangeOf(step.target)
  const power = powerOf(step.target)
  return (
    <li className={own.step}>
      <span className={own.kind}>{KIND_WORDS[step.kind]}</span>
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
          <span className={own.share}>power {power}</span>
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
