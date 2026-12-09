import { renderHook } from '@testing-library/react'
import type { ReactNode } from 'react'
import { expect, it, vi } from 'vitest'
import { AskCoachContext, useAskCoach } from './askCoach'

/** How a screen asks for the coach (step C3 of the coach). */

it('gives nothing to a screen shown outside the frame, which then offers no way to ask', () => {
  const { result } = renderHook(() => useAskCoach())

  expect(result.current).toBeNull()
})

it('gives what the frame provides', () => {
  const ask = vi.fn()
  const wrapper = ({ children }: { children: ReactNode }) => (
    <AskCoachContext.Provider value={ask}>{children}</AskCoachContext.Provider>
  )

  const { result } = renderHook(() => useAskCoach(), { wrapper })
  result.current?.('Draft it.')

  expect(ask).toHaveBeenCalledWith('Draft it.')
})
