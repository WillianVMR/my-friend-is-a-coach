import { useQuery } from '@tanstack/react-query'
import { getJson, postJson } from './http'
import type {
  IntervalsThresholds,
  ThresholdConfirmation,
  Thresholds,
} from './types'
import { whenAwake } from './wake'

/** The athlete's thresholds: what holds, confirming one, and what Intervals.icu holds (spec 3.1, 16). */

export type {
  IntervalsThreshold,
  IntervalsThresholds,
  ThresholdConfirmation,
  ThresholdKind,
  ThresholdOf,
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
): Promise<Thresholds> {
  return whenAwake(() =>
    postJson<Thresholds>('/api/v1/athlete/thresholds', said),
  )
}

/**
 * What Intervals.icu holds for the same thresholds now.
 *
 * Answering it, the backend asks Intervals.icu. So it is asked only once the
 * athlete wants to see it (`asked`), not whenever the screen opens.
 */
export function useThresholdsAtIntervals(asked: boolean) {
  return useQuery({
    // Apart from the thresholds themselves: confirming one changes nothing there.
    queryKey: ['athlete', 'thresholds-at-intervals'],
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<IntervalsThresholds>('/api/v1/athlete/thresholds/intervals'),
        signal,
      ),
    enabled: asked,
  })
}
