import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { stubBackend } from '../test/backend'
import { renderApp } from '../test/render'
import { settingsRoutes } from '../test/settings'

/** Its other tests are in `settings/LanguageSection.languages.test.tsx`. */
describe('the Language section, while only English is offered', () => {
  it('is not drawn, not linked, and nowhere to arrive', async () => {
    const calls = stubBackend(settingsRoutes())
    renderApp('/settings#language')

    const links = within(
      await screen.findByRole('navigation', { name: 'On this page' }),
    )
    await waitFor(() =>
      expect(calls.map((call) => call.path)).toContain('/api/v1/plan'),
    )
    expect(links.queryByRole('link', { name: 'Language' })).toBeNull()
    expect(screen.queryByRole('region', { name: 'Language' })).toBeNull()
    expect(document.getElementById('language')).toBeNull()
    expect(document.body).toHaveFocus()
    expect(calls.filter((call) => call.path.includes('language'))).toEqual([])
  })
})
