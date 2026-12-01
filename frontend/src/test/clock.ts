import { vi } from 'vitest'

/**
 * Make it noon on `day` (YYYY-MM-DD) for one test.
 *
 * Only the date is replaced. Timers stay real, so waiting for the screen to
 * change works as in any other test. `setup.ts` puts the real clock back.
 */
export function itIs(day: string) {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(`${day}T12:00:00Z`))
}
