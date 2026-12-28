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
  formatDay,
  formatDurationToTheSecond,
  formatMetres,
} from '../../format'
import { useWords } from '../../words/useLanguage'
import styles from './settings.module.css'
import { written } from './thresholdWords'
import { UseThis } from './UseThis'
import {
  shownTableWords,
  swimsShowWords,
  swimVerdictWords,
} from './whatTrainingShowsWords'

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
  const words = useWords(swimsShowWords)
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
  const words = useWords(swimsShowWords)
  const { swims, laps } = proposal
  return (
    <>
      {proposal.why !== null && <p>{proposal.why}.</p>}
      <p>{words.read(swims, proposal.first_day, proposal.last_day)}</p>
      <Waiting waiting={proposal.waiting} sentence={words.waitingForOne} />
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
  const words = useWords(swimsShowWords)
  const { verdict } = proposal
  const mayBeTaken = verdict === 'candidate' || verdict === 'faster'
  return (
    <>
      <p>
        {words.pointTo(
          proposal.swims,
          proposal.first_day,
          proposal.last_day,
          written('css', css),
          (text) => (
            <strong>{text}</strong>
          ),
        )}
      </p>
      <Waiting waiting={proposal.waiting} sentence={words.waitingToChange} />
      <Verdict proposal={proposal} />
      <p className={styles.aside}>{proposal.assumes}</p>
      <Laps laps={proposal.laps} />
      {mayBeTaken && (
        <button type="button" className="button" onClick={() => onUse(css)}>
          <UseThis which="swim_css" />
        </button>
      )}
    </>
  )
}

/** What the CSS makes of the one in force, as the server's verdict says. */
function Verdict({ proposal }: { proposal: SwimThresholdProposal }) {
  const words = useWords(swimVerdictWords)
  const { verdict, in_force_s_per_100m, difference } = proposal
  if (verdict === 'candidate') {
    return <p className={styles.verdict}>{words.candidate}</p>
  }
  if (verdict === 'no_fit' || in_force_s_per_100m === null) return null
  const held = written('css', in_force_s_per_100m)
  if (verdict === 'in_line') {
    return (
      <p className={styles.verdict}>{words.in_line(held, proposal.margin)}</p>
    )
  }
  if (difference === null) return null
  return <p className={styles.verdict}>{words[verdict](held, difference)}</p>
}

/** The laps the CSS is read from, in a table folded away. */
function Laps({ laps }: { laps: SwimProposalLap[] }) {
  const words = useWords(swimsShowWords)
  const heads = useWords(shownTableWords)
  return (
    <details className={styles.earlier}>
      <summary>{words.behindIt}</summary>
      <div className={styles.tableFrame}>
        <table className={styles.table}>
          <caption>{words.fastest}</caption>
          <thead>
            <tr>
              <th scope="col">{heads.distance}</th>
              <th scope="col">{heads.time}</th>
              <th scope="col">{heads.day}</th>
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
