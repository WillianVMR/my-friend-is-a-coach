import { useQuery } from '@tanstack/react-query'
import { getJson, postJson, putJson } from './http'
import type {
  EventChanged,
  EventSent,
  Goals,
  MarkerChanged,
  MarkerSent,
} from './types'
import { whenAwake } from './wake'

/**
 * The athlete's goals: the events and marker goals in force, several at once
 * since step 17 of stage 3, or the base when there is none, and the goals
 * before them (spec 3.2). Whether a goal is in force, past or may be taken
 * back, and whether a marker goal's target is reached, is the server's to say.
 */

export type {
  EventChanged,
  EventSent,
  Goal,
  GoalBounds,
  GoalDiscipline,
  GoalMarker,
  GoalPriority,
  GoalState,
  Goals,
  GoalTestDay,
  MarkerChanged,
  MarkerSent,
  NamedTriathlonFormat,
  TriathlonFormat,
  TriathlonFormatLegs,
  TriathlonLegs,
} from './types'

/** Where the goals are kept, once they have been read. */
export const goalsKey = ['athlete', 'goals'] as const

export function useGoals() {
  return useQuery({
    queryKey: goalsKey,
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<Goals>('/api/v1/goals'), signal),
  })
}

/**
 * Set an event in force. Answers with the goals as they then stand.
 *
 * The same event as one in force writes nothing, so this is safe to send
 * again, and a sleeping server is waited for like for a read (spec 5.4).
 */
export function setEvent(said: EventSent): Promise<Goals> {
  return whenAwake(() => postJson<Goals>('/api/v1/goals', said))
}

/**
 * Change an event, set it aside, or take it back. Answers with the goals as
 * they then stand. The same content as stored writes nothing, so this too is
 * safe to send again.
 */
export function changeEvent(id: string, said: EventChanged): Promise<Goals> {
  return whenAwake(() =>
    putJson<Goals>(`/api/v1/goals/${encodeURIComponent(id)}`, said),
  )
}

/**
 * Set a marker goal in force. Answers with the goals as they then stand.
 *
 * The same marker goal as one in force writes nothing, so this is safe to
 * send again, and a sleeping server is waited for like for a read (spec 5.4).
 */
export function setMarker(said: MarkerSent): Promise<Goals> {
  return whenAwake(() => postJson<Goals>('/api/v1/goals', said))
}

/**
 * Change a marker goal, set it aside, or take it back. Answers with the goals
 * as they then stand. The same content as stored writes nothing, so this too
 * is safe to send again.
 */
export function changeMarker(id: string, said: MarkerChanged): Promise<Goals> {
  return whenAwake(() =>
    putJson<Goals>(`/api/v1/goals/${encodeURIComponent(id)}`, said),
  )
}
