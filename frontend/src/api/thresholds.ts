import { useQuery } from '@tanstack/react-query'
import { getJson, postJson } from './http'
import type {
  CssFromTest,
  ProposalEstimate,
  ProposalShorterEstimate,
  ThresholdProposal,
  RunThresholdProposal,
  SwimThresholdProposal,
  CssTestTimes,
  IntervalsThresholds,
  ThresholdConfirmation,
  ThresholdProposals,
  Thresholds,
  ThresholdsConfirmed,
} from './types'
import { whenAwake } from './wake'

/**
 * The athlete's thresholds: what holds, confirming one, what Intervals.icu
 * holds, and what the rides show (spec 3.1, 8, 16).
 */

export type {
  BestTwentyMinutes,
  BikeThresholdKind,
  CssFromTest,
  CssTestTimes,
  IntervalsThreshold,
  IntervalsThresholds,
  PaceThresholdKind,
  ProposalBasis,
  ProposalCrossCheck,
  ProposalEffort,
  ProposalEstimate,
  ProposalShorterEstimate,
  ProposalVerdict,
  RunNoFit,
  RunProposalEffort,
  RunProposalVerdict,
  RunThresholdProposal,
  SwimNoFit,
  SwimProposalLap,
  SwimProposalVerdict,
  SwimThresholdProposal,
  ThresholdConfirmation,
  ThresholdKind,
  ThresholdOf,
  ThresholdProposal,
  ThresholdProposals,
  Thresholds,
  ThresholdSource,
  ThresholdValue,
} from './types'

/** Where the thresholds are kept, once they have been read. */
export const thresholdsKey = ['athlete', 'thresholds'] as const

export function useThresholds() {
  return useQuery({
    queryKey: thresholdsKey,
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<Thresholds>('/api/v1/athlete/thresholds'),
        signal,
      ),
  })
}

/**
 * Confirm a value for one threshold.
 *
 * Answers with the thresholds as they are afterwards. A value that already
 * holds on its day changes nothing, so this is safe to send again, and a
 * sleeping server is waited for like for a read (spec 5.4).
 */
export function confirmThreshold(
  said: ThresholdConfirmation,
): Promise<ThresholdsConfirmed> {
  return whenAwake(() =>
    postJson<ThresholdsConfirmed>('/api/v1/athlete/thresholds', said),
  )
}

/**
 * The CSS a 400 m and a 200 m test time give (spec 8.4), worked out by the
 * server from the times as the athlete typed them.
 *
 * It writes nothing and keeps no time: the answer is put into the CSS's form,
 * where the athlete confirms it with its day like any other value (decided by
 * the athlete on 2026-12-06, step 2 of stage 3). So it is safe to send again,
 * and a sleeping server is waited for like for a read (spec 5.4).
 */
export function cssFromTestTimes(times: CssTestTimes): Promise<CssFromTest> {
  return whenAwake(() =>
    postJson<CssFromTest>('/api/v1/athlete/thresholds/css-from-test', times),
  )
}

/** Where what Intervals.icu holds is kept, once asked. */
export const thresholdsAtIntervalsKey = [
  'athlete',
  'thresholds-at-intervals',
] as const

/**
 * What Intervals.icu holds for the same thresholds now.
 *
 * Answering it, the backend asks Intervals.icu. So it is asked only once the
 * athlete wants to see it (`asked`), not whenever the screen opens.
 */
export function useThresholdsAtIntervals(asked: boolean) {
  return useQuery({
    // Apart from the thresholds themselves: confirming one changes nothing there.
    queryKey: thresholdsAtIntervalsKey,
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<IntervalsThresholds>('/api/v1/athlete/thresholds/intervals'),
        signal,
      ),
    enabled: asked,
  })
}

/**
 * Where what the rides show is kept. Apart from the thresholds: its verdict
 * depends on the FTP in force, so a confirmation asks for it again.
 */
export const thresholdProposalsKey = ['athlete', 'threshold-proposals'] as const

/** The bike's FTP among the proposals, if the answer holds it. */
export function ftpProposal(
  answer: ThresholdProposals | undefined,
): ThresholdProposal | undefined {
  return answer?.proposals.find(
    (one): one is ThresholdProposal => one.kind === 'ftp',
  )
}

/** The run's threshold pace among the proposals, if the answer holds it. */
export function runProposal(
  answer: ThresholdProposals | undefined,
): RunThresholdProposal | undefined {
  return answer?.proposals.find(
    (one): one is RunThresholdProposal => one.kind === 'threshold_pace',
  )
}

/** The swim's CSS among the proposals, if the answer holds it. */
export function swimProposal(
  answer: ThresholdProposals | undefined,
): SwimThresholdProposal | undefined {
  return answer?.proposals.find(
    (one): one is SwimThresholdProposal => one.kind === 'css',
  )
}

/**
 * What the athlete model makes of the rides, the runs and the pool swims:
 * the FTP, the run's threshold pace and the swim's CSS they show, each held
 * against the one in force.
 */
export function useThresholdProposals() {
  return useQuery({
    queryKey: thresholdProposalsKey,
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<ThresholdProposals>('/api/v1/athlete/threshold-proposals'),
        signal,
      ),
  })
}

/**
 * The estimate the server's verdict rests on (its `basis`): the one taking it
 * as our estimate must send, since the server holds the value to that one.
 * Null when there is neither.
 */
export function restingOn(
  proposal: ThresholdProposal,
): ProposalEstimate | ProposalShorterEstimate | null {
  switch (proposal.basis) {
    case 'twenty_minutes':
      return proposal.estimate
    case 'shorter_efforts':
      return proposal.shorter
    case null:
      return null
  }
}
