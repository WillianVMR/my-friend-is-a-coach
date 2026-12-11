import { useId } from 'react'
import { Link } from 'react-router'
import type {
  Anchor,
  PlannedSport,
  SessionHrCeiling,
  SessionRepeat,
  SessionStep,
  StepKind,
} from '../../api/types'
import {
  formatDistance,
  formatDuration,
  formatHeartRate,
  formatPace,
  formatRange,
} from '../../format'
import own from './planned.module.css'

/**
 * A planned session's steps with their targets, as the page of a planned
 * session shows them (spec 14.3, step 12), and the coach's draft of a week's
 * sessions too (step C4 of the coach): one way of saying a step, wherever a
 * step is shown. Every number is the server's, the percentages beside a
 * target included; nothing here works one out (decisions D1 and D2).
 *
 * A list, not a table: a screen reader says how many steps there are and
 * where it is among them, and a repeat is an item that holds its own list, so
 * its steps are heard as inside it. A table has no way to hold rows under a
 * row.
 */
export function StepList({
  steps,
  sport,
}: {
  steps: (SessionStep | SessionRepeat)[]
  sport: PlannedSport
}) {
  return (
    <ol aria-label="Steps" className={own.steps}>
      {steps.map((item, index) =>
        'count' in item ? (
          <Repeat key={index} repeat={item} sport={sport} />
        ) : (
          <Step key={index} step={item} sport={sport} />
        ),
      )}
    </ol>
  )
}

/** What a step is for, in words: the screen's, not the server's. */
const KIND_WORDS: Record<StepKind, string> = {
  warmup: 'Warm-up',
  work: 'Work',
  recovery: 'Recovery',
  cooldown: 'Cool-down',
}

/**
 * The unit of a target, the threshold its percentage is of, and whether it is
 * a pace (seconds written as minutes and seconds), by its anchor. A step
 * against CSS has no percentage.
 */
const ANCHORS: Record<Anchor, { unit: string; of: string; pace: boolean }> = {
  ftp: { unit: ' W', of: 'FTP', pace: false },
  lthr: { unit: ' bpm', of: 'LTHR', pace: false },
  threshold_pace: { unit: '/km', of: 'threshold speed', pace: true },
  css: { unit: '/100 m', of: 'CSS', pace: true },
}

/** Whose LTHR a heart rate ceiling is below, by the session's sport, inside a sentence. */
const WHOSE_LTHR: Record<PlannedSport, string> = {
  bike: "the bike's",
  run: "the run's",
  swim: "the swim's",
}

/** "5 beats", or "1 beat". */
const beatsInWords = (beats: number) =>
  `${beats} ${beats === 1 ? 'beat' : 'beats'}`

/**
 * A heart rate ceiling in words (the Norwegian step of stage 3): its beats
 * per minute and how far below LTHR, both the server's; without the beats,
 * how far below LTHR and where the LTHR is confirmed to see them.
 */
function HrCeilingLine({
  ceiling,
  sport,
}: {
  ceiling: SessionHrCeiling
  sport: PlannedSport
}) {
  const below = beatsInWords(ceiling.below_lthr)
  return ceiling.beats === null ? (
    <p className={own.ceiling}>
      Heart rate at least {below} below your LTHR.{' '}
      <Link to="/settings#thresholds">
        Confirm {WHOSE_LTHR[sport]} LTHR in Settings
      </Link>{' '}
      to see it in beats.
    </p>
  ) : (
    <p className={own.ceiling}>
      Heart rate at or below {formatHeartRate(ceiling.beats)} ({below} below
      LTHR).
    </p>
  )
}

/** Whether two ceilings say the same, so a repeat says its ceiling once. */
const sameCeiling = (one: SessionHrCeiling, other: SessionHrCeiling) =>
  one.below_lthr === other.below_lthr && one.beats === other.beats

/**
 * One step: its kind in words, its length, its target and the share of its
 * threshold, and under it its heart rate ceiling unless its repeat says it.
 */
function Step({
  step,
  sport,
  ceiling = true,
}: {
  step: SessionStep
  sport: PlannedSport
  ceiling?: boolean
}) {
  const { unit, of, pace } = ANCHORS[step.anchor]
  const [low, high] = step.target
  // A pace's ends come from the server, the faster first.
  const target = pace
    ? low === high
      ? `${formatPace(low)}${unit}`
      : `${formatPace(low)}–${formatPace(high)}${unit}`
    : formatRange(low, high, unit)
  return (
    <li className={own.step}>
      <span className={own.kind}>{KIND_WORDS[step.kind]}</span>
      {' · '}
      {step.metres === null
        ? formatDuration(step.seconds)
        : // Only a swim's step is by distance.
          formatDistance(step.metres, 'swim')}
      {' · '}
      {target}
      {step.percent !== null && (
        <>
          {' · '}
          <span className={own.share}>
            {formatRange(step.percent[0], step.percent[1], '%')} of {of}
          </span>
        </>
      )}
      {ceiling && step.hr_ceiling !== null && (
        <HrCeilingLine ceiling={step.hr_ceiling} sport={sport} />
      )}
    </li>
  )
}

/**
 * Steps done a number of times over: the count, and the steps under it. When
 * more than one of its steps has a heart rate ceiling and all have the same,
 * it is said once, under the steps; otherwise each step says its own, so a
 * repeat with one work step says it under that step.
 */
function Repeat({
  repeat,
  sport,
}: {
  repeat: SessionRepeat
  sport: PlannedSport
}) {
  const countId = useId()
  const ceilings = repeat.steps.flatMap((step) =>
    step.hr_ceiling === null ? [] : [step.hr_ceiling],
  )
  const [first] = ceilings
  const shared =
    first !== undefined &&
    ceilings.length > 1 &&
    ceilings.every((one) => sameCeiling(one, first))
      ? first
      : null
  return (
    <li className={own.repeat}>
      <p id={countId} className={own.count}>
        {repeat.count} ×
      </p>
      <ol aria-labelledby={countId} className={own.steps}>
        {repeat.steps.map((step, index) => (
          <Step
            key={index}
            step={step}
            sport={sport}
            ceiling={shared === null}
          />
        ))}
      </ol>
      {shared !== null && <HrCeilingLine ceiling={shared} sport={sport} />}
    </li>
  )
}
