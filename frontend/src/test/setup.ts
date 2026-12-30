import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, expect, vi } from 'vitest'
import { forgetTheVersionInATest } from '../api/version'
import { takeUnexpectedRequests } from './backend'
import { onlyEnglish } from './language'
import { installViewport } from './viewport'

beforeEach(() => {
  // A wide screen, unless the test says it is on a phone.
  installViewport()
  // In English, with nothing else offered, unless the test says so.
  onlyEnglish()
  // As a page just loaded: no newer version seen, none looked for.
  forgetTheVersionInATest()
})

afterEach(() => {
  cleanup()
  // The real clock again, for a test that set the day.
  vi.useRealTimers()
  // A request the test gave no route for is a failure, even though the
  // application itself shows a message and carries on.
  expect(takeUnexpectedRequests()).toEqual([])
})
