import { useQuery, type QueryClient } from '@tanstack/react-query'
import { getJson, putJson } from './http'
import type { Profile, ProfileSent } from './types'
import { whenAwake } from './wake'

/**
 * The athlete's profile: the time zone, which the sync copies from
 * Intervals.icu and is changed there, and the sports practiced and the
 * heart-rate weighting, which the athlete sets here (spec 3.1). Whether a
 * set may be stored is the server's to say.
 */

export type { HrWeighting, PracticedSport, Profile, ProfileSent } from './types'

/** Where the profile is kept, once it has been read. */
export const profileKey = ['athlete', 'profile'] as const

export function useProfile() {
  return useQuery({
    queryKey: profileKey,
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<Profile>('/api/v1/athlete'), signal),
  })
}

/**
 * Store the sports practiced and the heart-rate weighting. Answers with the
 * profile as it then stands.
 *
 * The same profile twice writes nothing, so this is safe to send again, and a
 * sleeping server is waited for like for a read (spec 5.4).
 */
export function saveProfile(said: ProfileSent): Promise<Profile> {
  return whenAwake(() => putJson<Profile>('/api/v1/athlete', said))
}

/**
 * Have every screen ask again for what the loads feed, after the server
 * worked them out again before it answered: a confirmed threshold, any of
 * them, or a saved profile, whose heart-rate weighting the heart-rate loads
 * are worked out with (step 4 of stage 3) and whose two numbers mark workouts
 * hot and at altitude. Every number the Statistics screen
 * shows, each activity on the Calendar and the page of any one of them.
 */
export function askLoadsAgain(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: ['stats'] })
  void client.invalidateQueries({ queryKey: ['calendar'] })
  void client.invalidateQueries({ queryKey: ['activities'] })
}
