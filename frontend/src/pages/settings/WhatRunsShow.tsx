import { useId } from 'react'
import {
  runProposal,
  useThresholdProposals,
  type RunProposalEffort,
  type RunThresholdProposal,
} from '../../api/thresholds'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatDay, formatDuration, formatMetres } from '../../format'
import { useWords } from '../../words/useLanguage'
import styles from './settings.module.css'
import { written } from './thresholdWords'
import { UseThis } from './UseThis'
import {
  runsShowWords,
  runVerdictWords,
  shownTableWords,
} from './whatTrainingShowsWords'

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
  const words = useWords(runsShowWords)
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
  const words = useWords(runsShowWords)
  const { runs, efforts } = proposal
  return (
    <>
      {proposal.why !== null && <p>{proposal.why}.</p>}
      <p>{words.read(runs, proposal.first_day, proposal.last_day)}</p>
      <Waiting waiting={proposal.waiting} sentence={words.waitingForOne} />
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
  const words = useWords(runsShowWords)
  const { verdict } = proposal
  const mayBeTaken = verdict === 'candidate' || verdict === 'faster'
  return (
    <>
      <p>
        {words.pointTo(
          proposal.runs,
          proposal.first_day,
          proposal.last_day,
          written('threshold_pace', pace),
          (text) => (
            <strong>{text}</strong>
          ),
        )}
      </p>
      <Waiting waiting={proposal.waiting} sentence={words.waitingToChange} />
      <Verdict proposal={proposal} />
      <p className={styles.aside}>{proposal.assumes}</p>
      <Efforts efforts={proposal.efforts} />
      {mayBeTaken && (
        <button type="button" className="button" onClick={() => onUse(pace)}>
          <UseThis which="run_threshold_pace" />
        </button>
      )}
    </>
  )
}

/** What the pace makes of the one in force, as the server's verdict says. */
function Verdict({ proposal }: { proposal: RunThresholdProposal }) {
  const words = useWords(runVerdictWords)
  const { verdict, in_force_s_per_km, difference } = proposal
  if (verdict === 'candidate') {
    return <p className={styles.verdict}>{words.candidate}</p>
  }
  if (verdict === 'no_fit' || in_force_s_per_km === null) return null
  const held = written('threshold_pace', in_force_s_per_km)
  if (verdict === 'in_line') {
    return (
      <p className={styles.verdict}>{words.in_line(held, proposal.margin)}</p>
    )
  }
  if (difference === null) return null
  return <p className={styles.verdict}>{words[verdict](held, difference)}</p>
}

/** The best efforts the pace is read from, in a table folded away. */
function Efforts({ efforts }: { efforts: RunProposalEffort[] }) {
  const words = useWords(runsShowWords)
  const heads = useWords(shownTableWords)
  return (
    <details className={styles.earlier}>
      <summary>{words.behindIt}</summary>
      <div className={styles.tableFrame}>
        <table className={styles.table}>
          <caption>{words.furthest}</caption>
          <thead>
            <tr>
              <th scope="col">{heads.duration}</th>
              <th scope="col">{heads.distance}</th>
              <th scope="col">{heads.day}</th>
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
