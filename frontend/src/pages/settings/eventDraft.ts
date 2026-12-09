import type {
  EventSent,
  Goal,
  GoalDiscipline,
  GoalPriority,
  TriathlonFormat,
} from '../../api/goals'

/** What stands in the form of an event: the fields as typed, nothing read into them. */
export interface EventDraft {
  /** The event being changed; null for a new one. */
  id: string | null
  name: string
  discipline: GoalDiscipline
  date: string
  /** A single sport's distance; a triathlon has none of its own. */
  distance: string
  duration: string
  /** A triathlon's format; empty while none is chosen. */
  format: TriathlonFormat | ''
  /** A custom triathlon's legs, in km, as typed. */
  swim: string
  bike: string
  run: string
  priority: GoalPriority
  /** Counts the times the form was opened, so that each opening is a new form. */
  opened: number
}

/** An empty form for a new event: cycling, and priority A, as the server takes it when none is said. */
export function newEvent(opened: number): EventDraft {
  return {
    id: null,
    name: '',
    discipline: 'cycling',
    date: '',
    distance: '',
    duration: '',
    format: '',
    swim: '',
    bike: '',
    run: '',
    priority: 'A',
    opened,
  }
}

const typed = (km: number | null | undefined) =>
  km === null || km === undefined ? '' : String(km)

/**
 * The form for an event as stored, to change it: a triathlon with its format
 * and, when custom, its legs; any other discipline with its distance.
 */
export function storedEvent(goal: Goal, opened: number): EventDraft {
  const triathlon = goal.discipline === 'triathlon'
  const custom = triathlon && goal.format === 'custom'
  return {
    id: goal.id,
    name: goal.name ?? '',
    discipline: goal.discipline ?? 'cycling',
    date: goal.date ?? '',
    // A triathlon's distance is its legs added up, which the server does.
    distance: triathlon ? '' : typed(goal.distance_km),
    duration: goal.duration ?? '',
    format: triathlon ? (goal.format ?? '') : '',
    swim: custom ? typed(goal.legs?.swim_km) : '',
    bike: custom ? typed(goal.legs?.bike_km) : '',
    run: custom ? typed(goal.legs?.run_km) : '',
    priority: goal.priority ?? 'A',
    opened,
  }
}

/**
 * A distance as typed, as it is sent: null when empty, and 0 when it cannot be
 * read as a number, which the server refuses in its sentence rather than taking
 * it as if nothing were typed. A comma is not read as a decimal point, since
 * "1,000" would then be one kilometre; the form's hint says to write a point
 * instead. Nothing is multiplied or rounded: the server keeps it to the metre.
 */
function kilometres(text: string): number | null {
  const trimmed = text.trim()
  if (trimmed === '') return null
  const read = Number(trimmed)
  return Number.isFinite(read) ? read : 0
}

/**
 * What the form sends: the fields as typed, for the server to check.
 *
 * A single sport sends its distance and no format or legs; a triathlon sends
 * no distance, since the server adds its legs up, and legs only for a custom
 * format. An empty duration is null. The form has no lighter days yet, so it
 * sends none said, which the server reads for a B event alone.
 */
export function sent(draft: EventDraft): EventSent {
  const triathlon = draft.discipline === 'triathlon'
  const custom = triathlon && draft.format === 'custom'
  return {
    type: 'event',
    name: draft.name,
    discipline: draft.discipline,
    date: draft.date,
    format: triathlon && draft.format !== '' ? draft.format : null,
    legs: custom
      ? {
          swim_km: kilometres(draft.swim),
          bike_km: kilometres(draft.bike),
          run_km: kilometres(draft.run),
        }
      : null,
    distance_km: triathlon ? null : kilometres(draft.distance),
    duration: draft.duration.trim() === '' ? null : draft.duration,
    priority: draft.priority,
    light_days: null,
  }
}

/**
 * An event as the server gave it, as it is sent back to set it aside or take
 * it back: what the form would send had nothing been changed.
 */
export function givenBack(goal: Goal): EventSent {
  const triathlon = goal.discipline === 'triathlon'
  return {
    type: 'event',
    name: goal.name ?? '',
    discipline: goal.discipline ?? 'cycling',
    date: goal.date ?? '',
    format: triathlon ? goal.format : null,
    legs: triathlon && goal.format === 'custom' ? goal.legs : null,
    distance_km: triathlon ? null : goal.distance_km,
    duration: goal.duration,
    priority: goal.priority ?? 'A',
    light_days: goal.light_days,
  }
}
