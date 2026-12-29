import type {
  EventSent,
  Goal,
  GoalDiscipline,
  GoalPriority,
  TriathlonFormat,
} from '../../api/goals'
import { asSent, asTyped } from '../../words/typed'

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
  /**
   * A B event's lighter days, one of the whole numbers the server's bounds
   * allow; kept while another priority is chosen, and sent for a B event alone.
   */
  lightDays: number
  /** Counts the times the form was opened, so that each opening is a new form. */
  opened: number
}

/**
 * An empty form for a new event: cycling, and priority A, as the server takes
 * it when none is said; its lighter days at the server's default.
 */
export function newEvent(opened: number, lightDays: number): EventDraft {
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
    lightDays,
    opened,
  }
}

/** A stored distance as it fills a field, with the language's decimal mark. */
const typed = (km: number | null | undefined) =>
  km === null || km === undefined ? '' : asTyped(String(km))

/**
 * The form for an event as stored, to change it: a triathlon with its format
 * and, when custom, its legs; any other discipline with its distance. A B
 * event's lighter days are its own; any other's start at `lightDays`, the
 * server's default.
 */
export function storedEvent(
  goal: Goal,
  opened: number,
  lightDays: number,
): EventDraft {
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
    lightDays: goal.light_days ?? lightDays,
    opened,
  }
}

/**
 * A distance as typed, as it is sent: null when empty, and 0 when it cannot be
 * read as a number, which the server refuses in its sentence rather than taking
 * it as if nothing were typed. The decimal mark is the language's alone
 * (`words/typed.ts`): in English a comma is not read as one, since "1,000"
 * would then be one kilometre, and in Portuguese and Spanish a point is not.
 * The form's hint names the mark. Nothing is multiplied or rounded: the server
 * keeps it to the metre.
 */
function kilometres(text: string): number | null {
  const trimmed = text.trim()
  if (trimmed === '') return null
  const read = Number(asSent(trimmed))
  return Number.isFinite(read) ? read : 0
}

/**
 * What the form sends: the fields as typed, for the server to check.
 *
 * A single sport sends its distance and no format or legs; a triathlon sends
 * no distance, since the server adds its legs up, and legs only for a custom
 * format. An empty duration is null. A B event sends its lighter days, any
 * other event none.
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
    light_days: draft.priority === 'B' ? draft.lightDays : null,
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
