import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { timing, useWaking, whenAwake } from './wake'

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
})

it('says the server is waking only while a request waits for it', async () => {
  timing.slowMs = 5
  const waking = renderHook(() => useWaking())
  let answer: (value: string) => void = () => {}

  expect(waking.result.current).toBe(false)

  const request = whenAwake(
    () => new Promise<string>((resolve) => (answer = resolve)),
  )
  await waitFor(() => expect(waking.result.current).toBe(true))

  await act(async () => {
    answer('here')
    expect(await request).toBe('here')
  })
  expect(waking.result.current).toBe(false)
})
