import { type QueryKey } from '@tanstack/react-query'
import { useReducer } from 'react'
import { useReturnFocus } from '../settings/returnFocus'

/** Where the focus goes once an answer is shown: see `useAnswerFocus`. */
export type ReturnFocus = (...places: (() => HTMLElement | null)[]) => void

/**
 * Where the focus goes after an answer, for the component that shows the
 * answers and owns what they ask again (`key`, shown as `shown`): Planning's
 * Publish block and the page of a planned session.
 *
 * `useReturnFocus` moves the focus at a render of its owner once what is
 * shown is what is kept. An answer stores the places only after everything
 * asked again has answered, and the owner's render with the new answer may
 * have come before that, when a slower read answers last; the component that
 * stored them may be gone by then too (a session acknowledged moves to the
 * other list of the Publish block). So storing the places here also renders
 * the owner once: if what it shows is already what is kept, the focus moves
 * then; if not, at the render that shows it. `useReturnFocus` itself is
 * unchanged for its other callers.
 */
export function useAnswerFocus(key: QueryKey, shown: unknown): ReturnFocus {
  const returnFocus = useReturnFocus(key, shown)
  const [, render] = useReducer((times: number) => times + 1, 0)
  return (...places) => {
    returnFocus(...places)
    render()
  }
}
