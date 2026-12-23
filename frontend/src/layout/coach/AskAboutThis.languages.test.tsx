import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { createQueryClient } from '../../api/queryClient'
import { stubBackend } from '../../test/backend'
import { coachExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { AskAboutThis } from './AskAboutThis'
import { AskCoachContext } from './askCoach'

it.each([
  ['pt', 'Perguntar ao treinador sobre isto'],
  ['es', 'Preguntar al entrenador sobre esto'],
] as const)('asks the coach about a workout in %s', async (language, words) => {
  const user = userEvent.setup()
  speaking(language)
  stubBackend({ 'GET /api/v1/coach': () => Response.json(coachExample) })
  const attach = vi.fn()
  const workout = {
    kind: 'activity' as const,
    id: '019b0000-0000-7000-8000-00000000a001',
    day: '2026-12-06',
    title: 'Made-up ride',
  }
  render(
    <QueryClientProvider client={createQueryClient()}>
      <AskCoachContext.Provider value={{ ask: vi.fn(), attach }}>
        <AskAboutThis workout={workout} />
      </AskCoachContext.Provider>
    </QueryClientProvider>,
  )

  await user.click(await screen.findByRole('button', { name: words }))

  expect(attach).toHaveBeenCalledWith(workout)
})
