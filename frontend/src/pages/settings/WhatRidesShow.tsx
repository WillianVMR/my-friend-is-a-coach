import { useId } from 'react'
import { Link } from 'react-router'
import {
  useThresholdProposals,
  type ProposalCrossCheck,
  type ProposalEffort,
  type ProposalEstimate,
  type ProposalShorterEstimate,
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
 * What the rides show about the FTP: the estimate from the best 20 minutes
 * and the one from shorter efforts, what each stands on, and what the one the
 * verdict rests on makes of the FTP in force (spec 8.2).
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
      ) : ftp === undefined ? null : ftp.estimate === null &&
        ftp.shorter === null ? (
        <>
          <p>
            No ride with trainer power between {formatDay(ftp.first_day)} and{' '}
            {formatDay(ftp.last_day)} reaches 20 minutes, so there is no
            estimate.
          </p>
          <Waiting waiting={ftp.waiting} ending="may bring one" />
        </>
      ) : (
        <Estimates proposal={ftp} onUse={onUse} />
      )}
    </div>
  )
}

/**
 * The estimate from the best 20 minutes and the one from shorter efforts,
 * each where the answer gives it. The one the verdict rests on (`basis`)
 * carries the verdict and the button that takes it; the other says only how
 * far it is from the FTP in force, with the margin, in the server's numbers.
 */
function Estimates({
  proposal,
  onUse,
}: {
  proposal: ThresholdProposal
  onUse: (value: number) => void
}) {
  const { estimate, shorter, basis } = proposal
  return (
    <>
      {estimate === null ? (
        <>
          <p>
            No ride with trainer power between {formatDay(proposal.first_day)}{' '}
            and {formatDay(proposal.last_day)} reaches 20 minutes, so there is
            no estimate from the best 20 minutes.
          </p>
          <Waiting waiting={proposal.waiting} ending="may bring one" />
        </>
      ) : (
        <>
          <TwentyMinutes proposal={proposal} estimate={estimate} />
          {basis === 'twenty_minutes' ? (
            <>
              <Verdict proposal={proposal} of={estimate} />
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
          ) : (
            <Standing proposal={proposal} of={estimate} />
          )}
        </>
      )}
      {shorter !== null && (
        <div className={styles.second}>
          <Shorter shorter={shorter} />
          {basis === 'shorter_efforts' ? (
            <>
              <Verdict proposal={proposal} of={shorter} />
              <button
                type="button"
                className="button"
                onClick={() => onUse(shorter.value)}
                // Seen as the first's, inside its own block; heard apart from it.
                aria-label="Use the estimate from shorter efforts as FTP"
              >
                {'Use this '}
                <span className={styles.unseen}>as FTP</span>
              </button>
            </>
          ) : (
            <Standing proposal={proposal} of={shorter} />
          )}
        </div>
      )}
    </>
  )
}

function TwentyMinutes({
  proposal,
  estimate,
}: {
  proposal: ThresholdProposal
  estimate: ProposalEstimate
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
      <Efforts
        summary="The efforts behind the cross-check"
        caption="Best power from 3 to 15 minutes"
        efforts={check.efforts}
      />
    </>
  )
}

/** The estimate from shorter efforts: its value, what it comes from, and what it assumes. */
function Shorter({ shorter }: { shorter: ProposalShorterEstimate }) {
  return (
    <>
      <p>
        From shorter efforts: <strong>{formatWatts(shorter.value)}</strong>,{' '}
        {formatShare(shorter.share)} of their critical power of{' '}
        {formatWatts(shorter.critical_power)}.
      </p>
      <p className={styles.aside}>{shorter.assumes}</p>
      {/* The cross-check's table has the same caption: the summaries tell them apart. */}
      <Efforts
        summary="The efforts behind the estimate from shorter efforts"
        caption="Best power from 3 to 15 minutes"
        efforts={shorter.efforts}
      />
    </>
  )
}

/** The efforts a fit was made of, in a table folded away. */
function Efforts({
  summary,
  caption,
  efforts,
}: {
  summary: string
  caption: string
  efforts: ProposalEffort[]
}) {
  return (
    <details className={styles.earlier}>
      <summary>{summary}</summary>
      <div className={styles.tableFrame}>
        <table className={styles.table}>
          <caption>{caption}</caption>
          <thead>
            <tr>
              <th scope="col">Duration</th>
              <th scope="col">Power</th>
              <th scope="col">Day</th>
            </tr>
          </thead>
          <tbody>
            {efforts.map((effort) => (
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

/**
 * How far an estimate the verdict does not rest on is from the FTP in force,
 * and the margin, both as the server gives them. No verdict: that is the
 * other estimate's.
 */
function Standing({
  proposal,
  of,
}: {
  proposal: ThresholdProposal
  of: { difference: number | null; margin: number }
}) {
  const held = proposal.in_force
  if (held === null || of.difference === null) return null
  return (
    <p>
      It is {formatShareChange(of.difference)} against your FTP of{' '}
      {formatWatts(held)}. Within {formatShare(of.margin)} either way, an
      estimate is in line with it.
    </p>
  )
}

/**
 * What the estimate the verdict rests on makes of the FTP in force, as the
 * server's verdict says.
 */
function Verdict({
  proposal,
  of,
}: {
  proposal: ThresholdProposal
  of: { difference: number | null; margin: number }
}) {
  const { verdict, in_force: held } = proposal
  const { difference } = of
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
        It is in line with {yours}: within {formatShare(of.margin)}.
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
