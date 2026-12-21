import { useId } from 'react'
import {
  swimProposal,
  useThresholdProposals,
  type SwimProposalLap,
  type SwimThresholdProposal,
} from '../../api/thresholds'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  countOf,
  formatDay,
  formatDurationToTheSecond,
  formatMetres,
  formatShare,
  formatShareChange,
} from '../../format'
import styles from './settings.module.css'
import { written } from './thresholdWords'

/** Where the block stands on the page. */
export const SWIMS_SHOW_ID = 'what-your-swims-show'

/**
 * What the pool swims show about the swim's CSS: the CSS the fastest 400 m
 * and 200 m laps of the last 90 days give by the test's formula, and what it
 * makes of the CSS in force (step A4 of stage 5, spec 8.4).
 *
 * Every number and every verdict is the server's, the sentence of why no CSS
 * is proposed too: a lap's pace is never worked out here. This block chooses
 * its sentences by the verdict, never by the numbers. It is read and fails on
 * its own, like what the rides and the runs show.
 */
export function WhatSwimsShow({
  onUse,
}: {
  /** Put the CSS, in seconds per 100 m, into the CSS's form, to be confirmed there. */
  onUse: (css: number) => void
}) {
  const headingId = useId()
  const asked = useThresholdProposals()
  const swim = swimProposal(asked.data)

  return (
    <div
      role="group"
      aria-labelledby={headingId}
      id={SWIMS_SHOW_ID}
      className={`${styles.block} ${styles.shown}`}
    >
      {/* Under the swim's sub-heading in the Thresholds section. */}
      <h4 id={headingId} className={styles.subheading}>
        What your swims show
      </h4>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : swim === undefined ? null : swim.verdict === 'no_fit' ||
        swim.css_s_per_100m === null ? (
        <NoFit proposal={swim} />
      ) : (
        <Proposed proposal={swim} css={swim.css_s_per_100m} onUse={onUse} />
      )}
    </div>
  )
}

/** No CSS stands: why, in the server's sentence, what was read, and the laps there are. */
function NoFit({ proposal }: { proposal: SwimThresholdProposal }) {
  const { swims, laps } = proposal
  return (
    <>
      {proposal.why !== null && <p>{proposal.why}.</p>}
      <p>
        Between {formatDay(proposal.first_day)} and{' '}
        {formatDay(proposal.last_day)},{' '}
        {countOf(swims, 'pool swim was', 'pool swims were')} read.
      </p>
      <Waiting waiting={proposal.waiting} ending="may bring one" />
      {laps.length > 0 && <Laps laps={laps} />}
    </>
  )
}

/** A CSS the laps give, what it makes of the one in force, and what it assumes. */
function Proposed({
  proposal,
  css,
  onUse,
}: {
  proposal: SwimThresholdProposal
  css: number
  onUse: (css: number) => void
}) {
  const { verdict } = proposal
  const mayBeTaken = verdict === 'candidate' || verdict === 'faster'
  return (
    <>
      <p>
        The fastest 400 m and the fastest 200 m laps of your{' '}
        {countOf(proposal.swims, 'pool swim', 'pool swims')} between{' '}
        {formatDay(proposal.first_day)} and {formatDay(proposal.last_day)} point
        to a CSS of <strong>{written('css', css)}</strong>.
      </p>
      <Waiting waiting={proposal.waiting} ending="may change it" />
      <Verdict proposal={proposal} />
      <p className={styles.aside}>{proposal.assumes}</p>
      <Laps laps={proposal.laps} />
      {mayBeTaken && (
        <button type="button" className="button" onClick={() => onUse(css)}>
          {/* The space stands outside the hidden part, or the words run together. */}
          {'Use this '}
          <span className={styles.unseen}>as the swim’s CSS</span>
        </button>
      )}
    </>
  )
}

/** What the CSS makes of the one in force, as the server's verdict says. */
function Verdict({ proposal }: { proposal: SwimThresholdProposal }) {
  const { verdict, in_force_s_per_100m: held, difference } = proposal
  if (verdict === 'candidate') {
    return (
      <p className={styles.verdict}>
        No CSS is set yet. This one can be your first.
      </p>
    )
  }
  if (held === null) return null
  const yours = `your CSS of ${written('css', held)}`
  if (verdict === 'in_line') {
    return (
      <p className={styles.verdict}>
        It is in line with {yours}: within {formatShare(proposal.margin)}. There
        is nothing to take.
      </p>
    )
  }
  if (difference === null) return null
  const by = `${formatShareChange(difference)} in time per 100 m`
  switch (verdict) {
    case 'faster':
      return (
        <p className={styles.verdict}>
          It is faster than {yours}: {by}. A new CSS is proposed.
        </p>
      )
    case 'slower':
      return (
        <p className={styles.verdict}>
          It is slower than {yours}: {by}. It is not proposed: a lap in training
          shows what you swam, not what you could have.
        </p>
      )
    default:
      return null
  }
}

/** The laps the CSS is read from, in a table folded away. */
function Laps({ laps }: { laps: SwimProposalLap[] }) {
  return (
    <details className={styles.earlier}>
      <summary>The laps behind it</summary>
      <div className={styles.tableFrame}>
        <table className={styles.table}>
          <caption>Your fastest 400 m and 200 m laps in the pool</caption>
          <thead>
            <tr>
              <th scope="col">Distance</th>
              <th scope="col">Time</th>
              <th scope="col">Day</th>
            </tr>
          </thead>
          <tbody>
            {laps.map((lap) => (
              <tr key={lap.distance_m}>
                <th scope="row">{formatMetres(lap.distance_m)}</th>
                <td>{formatDurationToTheSecond(lap.moving_seconds)}</td>
                <td>{formatDay(lap.day)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

/** The pool swims of the period still waiting for their laps, if any are. */
function Waiting({ waiting, ending }: { waiting: number; ending: string }) {
  if (waiting === 0) return null
  return (
    <p className={styles.aside}>
      {countOf(waiting, 'pool swim', 'pool swims')} of these days still{' '}
      {waiting === 1 ? 'waits for its laps' : 'wait for their laps'}, and{' '}
      {ending}.
    </p>
  )
}
