import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { createQueryClient } from '../api/queryClient'
import { AppRoutes } from '../AppRoutes'
import { LanguageProvider } from '../words/LanguageProvider'

/** Render the whole application at `path`, as the browser would on load. */
export function renderApp(path: string) {
  return render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <LanguageProvider>
          <AppRoutes />
        </LanguageProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}
