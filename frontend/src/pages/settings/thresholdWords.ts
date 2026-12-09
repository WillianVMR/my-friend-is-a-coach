import type { PracticedSport } from '../../api/athlete'
import type {
  PaceThresholdKind,
  ThresholdKind,
  ThresholdSource,
} from '../../api/thresholds'
import { formatHeartRate, formatPace, formatWatts } from '../../format'

/**
 * A threshold in words, in one place: Settings, where thresholds are set,
 * and Statistics, which draws them over time, say them the same way.
 */

/** The sports, as their groups of thresholds are headed. */
export const SPORT_NAMES: Record<PracticedSport, string> = {
  bike: 'Bike',
  run: 'Run',
  swim: 'Swim',
}

/** A threshold's name, as its row is headed. */
export const NAMES: Record<ThresholdKind, string> = {
  ftp: 'FTP',
  lthr: 'LTHR',
  max_hr: 'Maximum heart rate',
  threshold_pace: 'Threshold pace',
  css: 'CSS',
}

/** A threshold's name inside a sentence, after the sport whose it is. */
export const SPOKEN: Record<ThresholdKind, string> = {
  ftp: 'FTP',
  lthr: 'LTHR',
  max_hr: 'maximum heart rate',
  threshold_pace: 'threshold pace',
  css: 'CSS',
}

/** The unit a value is typed in, as its field's label says it. */
export const UNITS: Record<ThresholdKind, string> = {
  ftp: 'in watts',
  lthr: 'in beats per minute',
  max_hr: 'in beats per minute',
  threshold_pace: 'per kilometre',
  css: 'per 100 m',
}

/**
 * How a pace is written, as the hint under its field says: the server's own
 * forms (`PACE_FORM` and `CSS_FORM` in the backend's pace.py), only a CSS
 * taking a half second.
 */
const PACE_FORMS: Record<PaceThresholdKind, string> = {
  threshold_pace: 'Minutes and two digits of seconds, like 4:05',
  css: 'Minutes and two digits of seconds, like 1:40, or with a half second, like 1:40.5',
}

/**
 * The hint under a field a value is typed in, from the server's bounds: the
 * Thresholds section's and a marker goal's target say it the same way.
 */
export function typingHint(
  kind: ThresholdKind,
  lowest: number,
  highest: number,
): string {
  return isPace(kind)
    ? `${PACE_FORMS[kind]}, from ${formatPace(lowest)} to ${formatPace(highest)}.`
    : `A whole number from ${lowest} to ${highest}.`
}

/** Where a value came from, inside a sentence. */
export const SOURCES: Record<ThresholdSource, string> = {
  manual: 'typed by hand',
  imported: 'from Intervals.icu',
  estimated: 'from our estimate',
}

export const isPace = (kind: ThresholdKind): kind is PaceThresholdKind =>
  kind === 'threshold_pace' || kind === 'css'

/**
 * A value as it is shown: watts, beats per minute, or a pace per kilometre
 * or per 100 m. The pace's seconds are the server's; they are only written.
 */
export function written(kind: ThresholdKind, value: number): string {
  switch (kind) {
    case 'ftp':
      return formatWatts(value)
    case 'threshold_pace':
      return `${formatPace(value)}/km`
    case 'css':
      return `${formatPace(value)}/100 m`
    default:
      return formatHeartRate(value)
  }
}
