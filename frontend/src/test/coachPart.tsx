import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { createQueryClient } from '../api/queryClient'

/**
 * Render one part of the coach's panel without the panel. `change` draws it
 * again with what a conversation read again gave.
 */
export function renderPart(part: ReactElement) {
  const client = createQueryClient()
  const around = (one: ReactElement) => (
    <QueryClientProvider client={client}>
      <MemoryRouter>{one}</MemoryRouter>
    </QueryClientProvider>
  )
  const { container, rerender } = render(around(part))
  return {
    container,
    change: (next: ReactElement) => rerender(around(next)),
  }
}

/** The text of each paragraph under `root` that is not in a closed part. */
export const paragraphs = (root: Element) =>
  Array.from(root.querySelectorAll('p'))
    .filter((one) => one.closest('[hidden]') === null)
    .map((one) => one.textContent)
