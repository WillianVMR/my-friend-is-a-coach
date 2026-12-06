import { useId } from 'react'
import { Link } from 'react-router'
import {
  useThresholdProposals,
  type ProposalCrossCheck,
  type ProposalEstimate,
  type ThresholdProposal,
} from '../../api/thresholds'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  countOf,
  formatDay,
  formatDuration,
  formatShare,
  formatShareChange,
  formatWatts,
} from '../../format'
import styles from './settings.module.css'

/** Where the block stands on the page, so the note at the FTP can lead to it. */
export const RIDES_SHOW_ID = 'what-your-rides-show'

/**
 * What the rides show about the FTP: the estimate, what it stands on, and
 * what it makes of the FTP in force (spec 8).
 *
 * Every number and every verdict is the server's. This block chooses its
 * sentences by the verdict and by what is there, never by the numbers. It is
 * read and fails on its own: the thresholds above stay usable without it.
 */
export function WhatRidesShow({
  onUse,
}: {
  /** Put the estimate into the FTP's form, to be confirmed there. */
  onUse: (value: number) => void
}) {
  const headingId = useId()
  const asked = useThresholdProposals()
  const ftp = asked.data?.proposals.find((one) => one.kind === 'ftp')

  return (
    <div
      role="group"
      aria-labelledby={headingId}
      id={RIDES_SHOW_ID}
      className={`${styles.block} ${styles.shown}`}
    >
      {/* Under the bike's sub-heading in the Thresholds section. */}
      <h4 id={headingId} className={styles.subheading}>
        What your rides show
      </h4>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : ftp === undefined ? null : ftp.estimate === null ? (
        <>
          <p>
            No ride with trainer power between {formatDay(ftp.first_day)} and{' '}
            {formatDay(ftp.last_day)} reaches 20 minutes, so there is no
            estimate.
          </p>
          <Waiting waiting={ftp.waiting} ending="may bring one" />
        </>
      ) : (
        <Estimate proposal={ftp} estimate={ftp.estimate} onUse={onUse} />
      )}
    </div>
  )
}

function Estimate({
  proposal,
  estimate,
  onUse,
}: {
  proposal: ThresholdProposal
  estimate: ProposalEstimate
  onUse: (value: number) => void
}) {
  const { best } = estimate
  return (
    <>
      <p>
        Best 20 minutes: {formatWatts(best.watts)} on {formatDay(best.day)}, in{' '}
        <Link to={`/calendar/activity/${best.activity_id}`}>
          {best.name ?? 'that ride'}
        </Link>
        .
      </p>
      <p>
        {formatShare(estimate.share)} of it:{' '}
        <strong>{formatWatts(estimate.value)}</strong>.
      </p>
      <p>
        From {countOf(proposal.rides, 'ride', 'rides')} between{' '}
        {formatDay(proposal.first_day)} and {formatDay(proposal.last_day)}.
      </p>
      {estimate.cross_check === null ? (
        <p>
          There are too few efforts from 3 to 15 minutes to check it against.
        </p>
      ) : (
        <CrossCheck check={estimate.cross_check} />
      )}
      <Waiting waiting={proposal.waiting} ending="may raise it" />
      <Verdict proposal={proposal} estimate={estimate} />
      <button
        type="button"
        className="button"
        onClick={() => onUse(estimate.value)}
      >
        {/* The space stands outside the hidden part, or the words run together. */}
        {'Use this '}
        <span className={styles.unseen}>as FTP</span>
      </button>
    </>
  )
}

function CrossCheck({ check }: { check: ProposalCrossCheck }) {
  const tolerance = formatShare(check.tolerance)
  return (
    <>
      <p>
        Efforts from 3 to 15 minutes give a critical power of{' '}
        {formatWatts(check.critical_power)},{' '}
        {formatShareChange(check.difference)} against the estimate.{' '}
        {check.supports
          ? `That supports it: it may be higher, or up to ${tolerance} lower.`
          : `That is more than ${tolerance} lower, so they do not support it.`}
      </p>
      <details className={styles.earlier}>
        <summary>The efforts behind the cross-check</summary>
        <div className={styles.tableFrame}>
          <table className={styles.table}>
            <caption>Best power from 3 to 15 minutes</caption>
            <thead>
              <tr>
                <th scope="col">Duration</th>
                <th scope="col">Power</th>
                <th scope="col">Day</th>
              </tr>
            </thead>
            <tbody>
              {check.efforts.map((effort) => (
                <tr key={effort.seconds}>
                  <th scope="row">{formatDuration(effort.seconds)}</th>
                  <td>{formatWatts(effort.watts)}</td>
                  <td>{formatDay(effort.day)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  )
}

/** The rides of the period still waiting for their numbers, if any are. */
function Waiting({ waiting, ending }: { waiting: number; ending: string }) {
  if (waiting === 0) return null
  return (
    <p className={styles.aside}>
      {countOf(waiting, 'ride', 'rides')} of these days still{' '}
      {waiting === 1 ? 'waits for its numbers' : 'wait for their numbers'}, and{' '}
      {ending}.
    </p>
  )
}

/** What the estimate makes of the FTP in force, as the server's verdict says. */
function Verdict({
  proposal,
  estimate,
}: {
  proposal: ThresholdProposal
  estimate: ProposalEstimate
}) {
  const { verdict, in_force: held } = proposal
  const { difference } = estimate
  if (verdict === 'candidate') {
    return (
      <p className={styles.verdict}>
        No FTP is set yet. Your rides show at least this much, so it can be your
        first FTP.
      </p>
    )
  }
  if (held === null) return null
  const yours = `your FTP of ${formatWatts(held)}`
  if (verdict === 'in_line') {
    return (
      <p className={styles.verdict}>
        It is in line with {yours}: within {formatShare(estimate.margin)}.
      </p>
    )
  }
  if (difference === null) return null
  const against = `It is ${formatShareChange(difference)} against ${yours}`
  switch (verdict) {
    case 'proposed':
      return <p className={styles.verdict}>{against}: a new FTP is proposed.</p>
    case 'unsupported':
      return (
        <p className={styles.verdict}>
          {against}, but it is not proposed: the shorter efforts do not support
          it.
        </p>
      )
    case 'below':
      return (
        <p className={styles.verdict}>
          {against}. It is not proposed: a best effort shows what you rode, not
          what you could have.
        </p>
      )
    case 'no_estimate':
      return null
  }
}
