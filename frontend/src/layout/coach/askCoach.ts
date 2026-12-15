import { createContext, useContext } from 'react'
import type { ShownAbout } from '../../api/types'

/** A workout a screen attaches to the next message to the coach: what its page knows of it. */
export type AttachedWorkout = ShownAbout

/**
 * How a screen asks for the coach. The panel and its box belong to the frame
 * around every screen (`AppShell`), which provides this.
 *
 * - `ask(text)` (step C3 of the coach): open the panel and put `text` in its
 *   message box, unsent. The box takes the text only while it is empty, and
 *   not while a turn runs.
 * - `attach(workout)`: open the panel and add the workout to what the box
 *   holds for the next message: once, and three at most. It may be attached
 *   while a turn runs; it waits in the box.
 */
export interface AskCoach {
  ask: (text: string) => void
  attach: (workout: AttachedWorkout) => void
}

export const AskCoachContext = createContext<AskCoach | null>(null)

/** How to ask for the coach; null for a screen shown outside the frame, which then offers nothing. */
export function useAskCoach(): AskCoach | null {
  return useContext(AskCoachContext)
}
