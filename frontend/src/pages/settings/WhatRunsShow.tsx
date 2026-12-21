import { useId } from 'react'
import {
  runProposal,
  useThresholdProposals,
  type RunProposalEffort,
  type RunThresholdProposal,
} from '../../api/thresholds'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  countOf,
  formatDay,
  formatDuration,
  formatMetres,
  formatShare,
  formatShareChange,
} from '../../format'
import styles from './settings.module.css'
import { written } from './thresholdWords'

/** Where the block stands on the page. */
export const RUNS_SHOW_ID = 'what-your-runs-show'

/**
 * What the runs show about the run's threshold pace: the pace the best
 * efforts of the outdoor runs point to, hills corrected, and what it makes of
 * the pace in force (step A2 of stage 5, spec 8.3).
 *
 * Every number and every verdict is the server's, the sentence of why no pace
 * is proposed too. This block chooses its sentences by the verdict, never by
 * the numbers. It is read and fails on its own, like what the rides show: the
 * thresholds above stay usable without it.
 */
export function WhatRunsShow({
  onUse,
}: {
  /** Put the pace, in seconds per kilometre, into the threshold pace's form, to be confirmed there. */
  onUse: (pace: number) => void
}) {
  const headingId = useId()
  const asked = useThresholdProposals()
  const run = runProposal(asked.data)

  return (
    <div
      role="group"
      aria-labelledby={headingId}
      id={RUNS_SHOW_ID}
      className={`${styles.block} ${styles.shown}`}
    >
      {/* Under the run's sub-heading in the Thresholds section. */}
      <h4 id={headingId} className={styles.subheading}>
        What your runs show
      </h4>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : run === undefined ? null : run.verdict === 'no_fit' ||
        run.pace_s_per_km === null ? (
        <NoFit proposal={run} />
      ) : (
        <Proposed proposal={run} pace={run.pace_s_per_km} onUse={onUse} />
      )}
    </div>
  )
}

/** No pace stands: why, in the server's sentence, what was read, and the efforts there are. */
function NoFit({ proposal }: { proposal: RunThresholdProposal }) {
  const { runs, efforts } = proposal
  return (
    <>
      {proposal.why !== null && <p>{proposal.why}.</p>}
      <p>
        Between {formatDay(proposal.first_day)} and{' '}
        {formatDay(proposal.last_day)},{' '}
        {countOf(runs, 'outdoor run was', 'outdoor runs were')} read.
      </p>
      <Waiting waiting={proposal.waiting} ending="may bring one" />
      {efforts.length > 0 && <Efforts efforts={efforts} />}
    </>
  )
}

/** A pace the efforts point to, what it makes of the one in force, and what it assumes. */
function Proposed({
  proposal,
  pace,
  onUse,
}: {
  proposal: RunThresholdProposal
  pace: number
  onUse: (pace: number) => void
}) {
  const { verdict } = proposal
  const mayBeTaken = verdict === 'candidate' || verdict === 'faster'
  return (
    <>
      <p>
        Your best efforts on{' '}
        {countOf(proposal.runs, 'outdoor run', 'outdoor runs')} between{' '}
        {formatDay(proposal.first_day)} and {formatDay(proposal.last_day)},
        hills corrected, point to a threshold pace of{' '}
        <strong>{written('threshold_pace', pace)}</strong>.
      </p>
      <Waiting waiting={proposal.waiting} ending="may change it" />
      <Verdict proposal={proposal} />
      <p className={styles.aside}>{proposal.assumes}</p>
      <Efforts efforts={proposal.efforts} />
      {mayBeTaken && (
        <button type="button" className="button" onClick={() => onUse(pace)}>
          {/* The space stands outside the hidden part, or the words run together. */}
          {'Use this '}
          <span className={styles.unseen}>as the run’s threshold pace</span>
        </button>
      )}
    </>
  )
}

/** What the pace makes of the one in force, as the server's verdict says. */
function Verdict({ proposal }: { proposal: RunThresholdProposal }) {
  const { verdict, in_force_s_per_km: held, difference } = proposal
  if (verdict === 'candidate') {
    return (
      <p className={styles.verdict}>
        No threshold pace is set yet. This one can be your first.
      </p>
    )
  }
  if (held === null) return null
  const yours = `your threshold pace of ${written('threshold_pace', held)}`
  if (verdict === 'in_line') {
    return (
      <p className={styles.verdict}>
        It is in line with {yours}: within {formatShare(proposal.margin)}. There
        is nothing to take.
      </p>
    )
  }
  if (difference === null) return null
  const by = `${formatShareChange(difference)} in time per kilometre`
  switch (verdict) {
    case 'faster':
      return (
        <p className={styles.verdict}>
          It is faster than {yours}: {by}. A new threshold pace is proposed.
        </p>
      )
    case 'slower':
      return (
        <p className={styles.verdict}>
          It is slower than {yours}: {by}. It is not proposed: a best effort
          shows what you ran, not what you could have.
        </p>
      )
    default:
      return null
  }
}

/** The best efforts the pace is read from, in a table folded away. */
function Efforts({ efforts }: { efforts: RunProposalEffort[] }) {
  return (
    <details className={styles.earlier}>
      <summary>The best efforts behind it</summary>
      <div className={styles.tableFrame}>
        <table className={styles.table}>
          <caption>
            Your furthest distance from 3 to 30 minutes, hills corrected
          </caption>
          <thead>
            <tr>
              <th scope="col">Duration</th>
              <th scope="col">Distance</th>
              <th scope="col">Day</th>
            </tr>
          </thead>
          <tbody>
            {efforts.map((effort) => (
              <tr key={effort.duration_seconds}>
                <th scope="row">{formatDuration(effort.duration_seconds)}</th>
                <td>{formatMetres(effort.distance_m)}</td>
                <td>{formatDay(effort.day)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

/** The runs of the period still waiting for their numbers, if any are. */
function Waiting({ waiting, ending }: { waiting: number; ending: string }) {
  if (waiting === 0) return null
  return (
    <p className={styles.aside}>
      {countOf(waiting, 'run', 'runs')} of these days still{' '}
      {waiting === 1 ? 'waits for its numbers' : 'wait for their numbers'}, and{' '}
      {ending}.
    </p>
  )
}
