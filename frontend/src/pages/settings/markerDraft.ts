import type {
  Goal,
  GoalBounds,
  GoalMarker,
  GoalTestDay,
  MarkerSent,
} from '../../api/goals'
import { formatPaceForRequest } from '../../format'
import { asSent, asTyped } from '../../words/typed'
import { isPace } from './thresholdWords'

/** What stands in the form of a marker goal: the fields as typed, nothing read into them. */
export interface MarkerDraft {
  /** The marker goal being changed; null for a new one. */
  id: string | null
  marker: GoalMarker
  /** One of the lengths the server's bounds allow. */
  focusWeeks: number
  date: string
  /**
   * Whether the day is the athlete's: typed in the form, or stored. Until it
   * is, choosing a length puts in the day the server gives for that length.
   */
  dateTyped: boolean
  /** The target as typed: watts for an FTP, a pace written like 4:05 otherwise. */
  target: string
  /** Counts the times the form was opened, so that each opening is a new form. */
  opened: number
}

/** The day the server gives a block of `weeks` weeks to start from; empty when it gives none. */
const testDayOf = (testDays: GoalTestDay[], weeks: number) =>
  testDays.find((one) => one.focus_weeks === weeks)?.date ?? ''

/**
 * An empty form for a new marker goal: the first threshold the server lists,
 * its default length, and the day the server gives for that length.
 */
export function newMarker(
  opened: number,
  bounds: GoalBounds,
  testDays: GoalTestDay[],
): MarkerDraft {
  const weeks = bounds.focus_weeks.default
  return {
    id: null,
    marker: bounds.markers[0]?.marker ?? 'ftp',
    focusWeeks: weeks,
    date: testDayOf(testDays, weeks),
    dateTyped: false,
    target: '',
    opened,
  }
}

/**
 * A target as the server gave it, as it stands in a field: a pace as the
 * athlete types one in the language spoken (1:40.5), watts as their number.
 */
const targetText = (marker: GoalMarker, target: number | null) =>
  target === null
    ? ''
    : isPace(marker)
      ? asTyped(formatPaceForRequest(target))
      : String(target)

/** The form for a marker goal as stored, to change it. Its day is the athlete's. */
export function storedMarker(
  goal: Goal,
  opened: number,
  bounds: GoalBounds,
): MarkerDraft {
  const marker = goal.marker ?? bounds.markers[0]?.marker ?? 'ftp'
  return {
    id: goal.id,
    marker,
    focusWeeks: goal.focus_weeks ?? bounds.focus_weeks.default,
    date: goal.date ?? '',
    dateTyped: true,
    target: targetText(marker, goal.target),
    opened,
  }
}

/**
 * What choosing a length changes: the length, and the day the server gives for
 * it while the athlete has not typed one.
 */
export function withLength(
  draft: MarkerDraft,
  weeks: number,
  testDays: GoalTestDay[],
): Partial<MarkerDraft> {
  return draft.dateTyped
    ? { focusWeeks: weeks }
    : { focusWeeks: weeks, date: testDayOf(testDays, weeks) }
}

/**
 * What the form sends: the fields as typed, for the server to check.
 *
 * An empty target is no target, and both fields are left out. An FTP's target
 * goes as `target`, the number typed, or 0 when it cannot be read as one, which
 * the server refuses in its sentence rather than taking as no target. A pace
 * goes as `target_pace`, the text typed, which the server reads, with the
 * language's decimal mark made the server's.
 */
export function markerSent(draft: MarkerDraft): MarkerSent {
  const said: MarkerSent = {
    type: 'marker',
    marker: draft.marker,
    date: draft.date,
    focus_weeks: draft.focusWeeks,
  }
  const typed = draft.target.trim()
  if (typed === '') return said
  if (isPace(draft.marker))
    return { ...said, target_pace: asSent(draft.target) }
  const read = Number(typed)
  return { ...said, target: Number.isFinite(read) ? read : 0 }
}

/**
 * A marker goal as the server gave it, as it is sent back to set it aside or
 * take it back: what the form would send had nothing been changed.
 */
export function markerGivenBack(goal: Goal): MarkerSent {
  const marker = goal.marker ?? 'ftp'
  const said: MarkerSent = {
    type: 'marker',
    marker,
    date: goal.date ?? '',
    focus_weeks: goal.focus_weeks,
  }
  if (goal.target === null) return said
  return isPace(marker)
    ? { ...said, target_pace: formatPaceForRequest(goal.target) }
    : { ...said, target: goal.target }
}
