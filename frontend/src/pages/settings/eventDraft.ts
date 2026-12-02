import type { EventSent, Goal, GoalPriority } from '../../api/goals'

/** What stands in the form of an event: the fields as typed, nothing read into them. */
export interface EventDraft {
  /** The event being changed; null for a new one. */
  id: string | null
  name: string
  date: string
  distance: string
  duration: string
  priority: GoalPriority
  /** Counts the times the form was opened, so that each opening is a new form. */
  opened: number
}

/** An empty form for a new event: priority A, as the server takes it when none is said. */
export function newEvent(opened: number): EventDraft {
  return {
    id: null,
    name: '',
    date: '',
    distance: '',
    duration: '',
    priority: 'A',
    opened,
  }
}

/** The form for an event as stored, to change it. */
export function storedEvent(goal: Goal, opened: number): EventDraft {
  return {
    id: goal.id,
    name: goal.name ?? '',
    date: goal.date ?? '',
    distance: goal.distance_km === null ? '' : String(goal.distance_km),
    duration: goal.duration ?? '',
    priority: goal.priority ?? 'A',
    opened,
  }
}

/**
 * What the form sends: the fields as typed, for the server to check.
 *
 * An empty distance or duration is null. A distance that cannot be read as a
 * number is sent as 0, which the server refuses in its sentence about the
 * distance, rather than dropped as if nothing were typed. A comma is not
 * read as a decimal point, since "1,000" would then be one kilometre; the
 * form's hint says to write a point instead. Nothing is
 * multiplied or rounded: the server keeps the distance to the metre.
 */
export function sent(draft: EventDraft): EventSent {
  const distance = draft.distance.trim()
  const read = Number(distance)
  return {
    type: 'event',
    name: draft.name,
    discipline: 'cycling',
    date: draft.date,
    distance_km: distance === '' ? null : Number.isFinite(read) ? read : 0,
    duration: draft.duration.trim() === '' ? null : draft.duration,
    priority: draft.priority,
  }
}
