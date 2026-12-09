import { useQuery } from '@tanstack/react-query'
import { getJson, putJson } from './http'
import type { Preferences, PreferencesSent } from './types'
import { whenAwake } from './wake'

/**
 * The athlete's preferences for planning: the day of the long ride, the rest
 * day, where easy rides go, the day of the long run, the brick days and the
 * athlete's own split by sport (spec 3). Whether they can be is the server's to
 * say.
 */

export type {
  BrickKind,
  Bricks,
  EasyRides,
  Preferences,
  PreferencesSent,
  SplitRules,
  SplitShare,
} from './types'

/** Where the preferences are kept, once they have been read. */
export const preferencesKey = ['athlete', 'preferences'] as const

export function usePreferences() {
  return useQuery({
    queryKey: preferencesKey,
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<Preferences>('/api/v1/preferences'), signal),
  })
}

/**
 * Store the preferences. Answers with them as they then stand.
 *
 * The same preferences twice write nothing, so this is safe to send again,
 * and a sleeping server is waited for like for a read (spec 5.4).
 */
export function savePreferences(said: PreferencesSent): Promise<Preferences> {
  return whenAwake(() => putJson<Preferences>('/api/v1/preferences', said))
}
