import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, expect } from 'vitest'
import { takeUnexpectedRequests } from './backend'

afterEach(() => {
  cleanup()
  // A request the test gave no route for is a failure, even though the
  // application itself shows a message and carries on.
  expect(takeUnexpectedRequests()).toEqual([])
})
