import { renderHook } from '@testing-library/react'
import type { ReactNode } from 'react'
import { expect, it, vi } from 'vitest'
import { AskCoachContext, useAskCoach } from './askCoach'

/** How a screen asks for the coach (step C3 of the coach, and attaching a workout). */

it('gives nothing to a screen shown outside the frame, which then offers no way to ask', () => {
  const { result } = renderHook(() => useAskCoach())

  expect(result.current).toBeNull()
})

it('gives what the frame provides', () => {
  const ask = vi.fn()
  const attach = vi.fn()
  const wrapper = ({ children }: { children: ReactNode }) => (
    <AskCoachContext.Provider value={{ ask, attach }}>
      {children}
    </AskCoachContext.Provider>
  )

  const { result } = renderHook(() => useAskCoach(), { wrapper })
  result.current?.ask('Draft it.')
  const workout = {
    kind: 'activity' as const,
    id: '019b0000-0000-7000-8000-00000000a001',
    day: '2026-12-06',
    title: 'Made-up ride',
  }
  result.current?.attach(workout)

  expect(ask).toHaveBeenCalledWith('Draft it.')
  expect(attach).toHaveBeenCalledWith(workout)
})
