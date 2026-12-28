import type { QueryClient } from '@tanstack/react-query'
import { activityKey } from './activities'
import { askLoadsAgain } from './athlete'
import { ApiError, postFile, request } from './http'
import { syncStatusKey } from './sync'
import { thresholdProposalsKey } from './thresholds'
import type { FileStored } from './types'
import { whenAwake } from './wake'

/** Adding a workout from its own FIT file, and removing it (spec 7.7 and 16). */

export type { FileStored, StoredFromFile } from './types'

/**
 * Store what one file recorded. Its bytes are sent and nothing else of it:
 * its name never leaves the browser.
 *
 * The same file twice writes nothing, so this is safe to send again, and a
 * sleeping server is waited for like for a read (spec 5.4). `signal` stops
 * that waiting, not a request that is already on its way.
 */
export function addFile(file: File, signal?: AbortSignal): Promise<FileStored> {
  return whenAwake(
    () => postFile<FileStored>('/api/v1/activities/files', file),
    signal,
  )
}

/**
 * After files were stored: have asked again what a new recording changes. That
 * is every screen that shows loads, how many copies are set aside and numbers
 * still wait, and what the training shows of the thresholds.
 */
export function askAgainAfterFiles(client: QueryClient): void {
  askLoadsAgain(client)
  void client.invalidateQueries({ queryKey: syncStatusKey })
  void client.invalidateQueries({ queryKey: thresholdProposalsKey })
}

/**
 * Remove an activity that came from a file, for good, or hide one that came
 * from Garmin, which the server tells apart. Sent once: a server that
 * is asleep is not waited for, and only the athlete sends it again. One that is
 * not there is removed, whatever removed it: an earlier request may have, with
 * its answer lost.
 */
export async function removeUpload(id: string): Promise<void> {
  try {
    await request('DELETE', `/api/v1/activities/${encodeURIComponent(id)}`)
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return
    throw error
  }
}

/**
 * After an upload was removed or a workout from Garmin hidden, or may have been:
 * drop what was read of it and of its recording, and have asked again what a
 * recording changes. Call it once the activity's page is left, or that page asks
 * for both again and says that it is not there.
 */
export function forgetUpload(client: QueryClient, id: string): void {
  client.removeQueries({ queryKey: activityKey(id) })
  askAgainAfterFiles(client)
}
