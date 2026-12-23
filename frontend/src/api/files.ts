import type { QueryClient } from '@tanstack/react-query'
import { askLoadsAgain } from './athlete'
import { postFile } from './http'
import { syncStatusKey } from './sync'
import { thresholdProposalsKey } from './thresholds'
import type { FileStored } from './types'
import { whenAwake } from './wake'

/** Adding a workout from its own FIT file (spec 7.7 and 16). */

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
