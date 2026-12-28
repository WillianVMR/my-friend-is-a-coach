import type { RaceTarget } from '../../api/raceDay'
import {
  formatPace,
  formatRange,
  formatSecondsChangeRange,
  formatShareRange,
} from '../../format'
import { wordsNow } from '../../words/catalog'
import { raceDayWords } from './raceDayWords'
import { thresholdShareWords } from './stepWords'

/**
 * How a race day's targets are said (step B2 of stage 5), on its legs and in
 * its warm-ups' steps. Every number is the server's: the resolved ends in the
 * athlete's units, the shares and the offsets as the race-day file gives
 * them. A share is written as a percentage, which is formatting; nothing is
 * worked out (decisions D1 and D2).
 */

/** Two paces the server gives, the faster first, with the unit once. */
export const paceRange = ([fast, slow]: [number, number], unit: string) =>
  fast === slow
    ? `${formatPace(fast)}${unit}`
    : `${formatPace(fast)}–${formatPace(slow)}${unit}`

/**
 * The range in the athlete's units: beats per minute for a ride, a pace per
 * kilometre for a run, per 100 m for a swim. Null when the threshold it is
 * resolved against is not set.
 */
export function rangeOf(target: RaceTarget): string | null {
  switch (target.anchor) {
    case 'lthr':
      return target.target_bpm === null
        ? null
        : formatRange(target.target_bpm[0], target.target_bpm[1], ' bpm')
    case 'threshold_pace':
      return target.target_s_per_km === null
        ? null
        : paceRange(target.target_s_per_km, '/km')
    case 'css':
      return target.target_s_per_100m === null
        ? null
        : paceRange(target.target_s_per_100m, '/100 m')
  }
}

/** What the range comes from: a share of the bike's LTHR or of the threshold speed, or seconds added to the CSS. */
export function shareOf(target: RaceTarget): string {
  if (target.css_offset_s_per_100m !== null) {
    const [low, high] = target.css_offset_s_per_100m
    return wordsNow(raceDayWords).cssOffset(formatSecondsChangeRange(low, high))
  }
  if (target.share_of_anchor === null) return ''
  const [low, high] = target.share_of_anchor
  return wordsNow(thresholdShareWords)[target.anchor](
    formatShareRange(low, high),
  )
}

/**
 * A ride's power equivalent: the watts with the share of FTP they stand for,
 * or the share alone without an FTP. Null for a run and a swim.
 */
export function powerOf(target: RaceTarget): string | null {
  if (target.power_share_of_ftp === null) return null
  const share = wordsNow(thresholdShareWords).ftp(
    formatShareRange(...target.power_share_of_ftp),
  )
  return target.power_watts === null
    ? share
    : `${formatRange(target.power_watts[0], target.power_watts[1], ' W')} (${share})`
}
