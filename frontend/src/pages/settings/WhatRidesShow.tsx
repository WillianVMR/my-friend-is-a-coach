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
import { formatDay, formatDuration, formatWatts } from '../../format'
import { useWords } from '../../words/useLanguage'
import styles from './settings.module.css'
import { thresholdOnButtonWords } from './thresholdWords'
import { UseThis } from './UseThis'
import {
  ridesShowWords,
  rideVerdictWords,
  shownTableWords,
} from './whatTrainingShowsWords'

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
  const words = useWords(ridesShowWords)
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
        {words.heading}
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
          <p>{words.noEstimate(ftp.first_day, ftp.last_day)}</p>
          <Waiting waiting={ftp.waiting} sentence={words.waitingForOne} />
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
  const words = useWords(ridesShowWords)
  const onButton = useWords(thresholdOnButtonWords)
  const { estimate, shorter, basis } = proposal
  return (
    <>
      {estimate === null ? (
        <>
          <p>
            {words.noneFromTwentyMinutes(proposal.first_day, proposal.last_day)}
          </p>
          <Waiting waiting={proposal.waiting} sentence={words.waitingForOne} />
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
                <UseThis which="bike_ftp" />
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
                aria-label={words.useShorter(onButton.bike_ftp)}
              >
                <UseThis which="bike_ftp" />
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

/** The value a sentence is about. */
const strong = (value: string) => <strong>{value}</strong>

function TwentyMinutes({
  proposal,
  estimate,
}: {
  proposal: ThresholdProposal
  estimate: ProposalEstimate
}) {
  const words = useWords(ridesShowWords)
  const { best } = estimate
  return (
    <>
      <p>
        {words.best(best.watts, best.day, best.name, (text) => (
          <Link to={`/calendar/activity/${best.activity_id}`}>{text}</Link>
        ))}
      </p>
      <p>{words.shareOfBest(estimate.share, estimate.value, strong)}</p>
      <p>{words.from(proposal.rides, proposal.first_day, proposal.last_day)}</p>
      {estimate.cross_check === null ? (
        <p>{words.tooFewToCheck}</p>
      ) : (
        <CrossCheck check={estimate.cross_check} />
      )}
      <Waiting waiting={proposal.waiting} sentence={words.waitingToRaise} />
    </>
  )
}

function CrossCheck({ check }: { check: ProposalCrossCheck }) {
  const words = useWords(ridesShowWords)
  return (
    <>
      <p>
        {words.crossCheck(check.critical_power, check.difference)}{' '}
        {check.supports
          ? words.supports(check.tolerance)
          : words.doesNotSupport(check.tolerance)}
      </p>
      <Efforts summary={words.behindTheCheck} efforts={check.efforts} />
    </>
  )
}

/** The estimate from shorter efforts: its value, what it comes from, and what it assumes. */
function Shorter({ shorter }: { shorter: ProposalShorterEstimate }) {
  const words = useWords(ridesShowWords)
  return (
    <>
      <p>
        {words.shorter(
          shorter.value,
          shorter.share,
          shorter.critical_power,
          strong,
        )}
      </p>
      <p className={styles.aside}>{shorter.assumes}</p>
      <Efforts summary={words.behindShorter} efforts={shorter.efforts} />
    </>
  )
}

/**
 * The efforts a fit was made of, in a table folded away. The two tables have
 * the same caption: the summaries tell them apart.
 */
function Efforts({
  summary,
  efforts,
}: {
  summary: string
  efforts: ProposalEffort[]
}) {
  const { bestPower } = useWords(ridesShowWords)
  const heads = useWords(shownTableWords)
  return (
    <details className={styles.earlier}>
      <summary>{summary}</summary>
      <div className={styles.tableFrame}>
        <table className={styles.table}>
          <caption>{bestPower}</caption>
          <thead>
            <tr>
              <th scope="col">{heads.duration}</th>
              <th scope="col">{heads.power}</th>
              <th scope="col">{heads.day}</th>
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
function Waiting({
  waiting,
  sentence,
}: {
  waiting: number
  sentence: (count: number) => string
}) {
  if (waiting === 0) return null
  return <p className={styles.aside}>{sentence(waiting)}</p>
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
  const words = useWords(ridesShowWords)
  const held = proposal.in_force
  if (held === null || of.difference === null) return null
  return <p>{words.standing(of.difference, held, of.margin)}</p>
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
  const words = useWords(rideVerdictWords)
  const { verdict, in_force: held } = proposal
  const { difference } = of
  if (verdict === 'candidate') {
    return <p className={styles.verdict}>{words.candidate}</p>
  }
  if (verdict === 'no_estimate' || held === null) return null
  if (verdict === 'in_line') {
    return <p className={styles.verdict}>{words.in_line(held, of.margin)}</p>
  }
  if (difference === null) return null
  return <p className={styles.verdict}>{words[verdict](held, difference)}</p>
}
