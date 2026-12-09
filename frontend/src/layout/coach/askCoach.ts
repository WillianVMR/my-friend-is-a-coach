import { createContext, useContext } from 'react'

/**
 * How a screen asks for the coach (step C3 of the coach): open the coach's
 * panel and put `text` in its message box, unsent. The panel and its box
 * belong to the frame around every screen (`AppShell`), which provides this.
 * The box takes the text only while it is empty, and not while a turn runs.
 */
export type AskCoach = (text: string) => void

export const AskCoachContext = createContext<AskCoach | null>(null)

/** How to ask for the coach; null for a screen shown outside the frame, which then offers nothing. */
export function useAskCoach(): AskCoach | null {
  return useContext(AskCoachContext)
}
