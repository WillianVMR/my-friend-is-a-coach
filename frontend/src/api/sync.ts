import { useQuery } from '@tanstack/react-query'
import { getJson } from './http'
import type { SyncStatus } from './types'
import { whenAwake } from './wake'

/** Bringing data in from Intervals.icu, and how that went (spec 7.2 and 16). */

export const syncStatusKey = ['sync', 'status'] as const

export function useSyncStatus() {
  return useQuery({
    queryKey: syncStatusKey,
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<SyncStatus>('/api/v1/sync/status'), signal),
  })
}
