import { screen, waitFor, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { PracticedSport } from '../../api/types'
import { stubBackend } from '../../test/backend'
import { preferencesExample, profileExample } from '../../test/examples'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'

/**
 * What the Preferences section opens with, in each of its eight forms: the
 * long run's day for an athlete who runs, the bricks and the split for one of
 * two sports or more, the double threshold days when the server offers them.
 * In English; the other languages are in `PreferencesSection.languages.test.tsx`.
 */

const FORMS: { sports: PracticedSport[]; doubles: boolean; said: string }[] = [
  {
    sports: ['bike'],
    doubles: false,
    said: 'How you like your week to go: the day of the long ride, a rest day, and where the easy rides are done.',
  },
  {
    sports: ['run'],
    doubles: false,
    said: 'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, and the day of the long run.',
  },
  {
    sports: ['bike', 'swim'],
    doubles: false,
    said: 'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the days of the bricks, and your own split.',
  },
  {
    sports: ['bike', 'run'],
    doubles: false,
    said: 'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the day of the long run, the days of the bricks, and your own split.',
  },
  {
    sports: ['bike'],
    doubles: true,
    said: 'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, and your double threshold days.',
  },
  {
    sports: ['run'],
    doubles: true,
    said: 'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the day of the long run, and your double threshold days.',
  },
  {
    sports: ['bike', 'swim'],
    doubles: true,
    said: 'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the days of the bricks, your own split, and your double threshold days.',
  },
  {
    sports: ['bike', 'run'],
    doubles: true,
    said: 'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the day of the long run, the days of the bricks, your own split, and your double threshold days.',
  },
]

it.each(FORMS)(
  'opens for $sports, double threshold days offered: $doubles',
  async ({ sports, doubles, said }) => {
    stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/athlete': () => Response.json({ ...profileExample, sports }),
      'GET /api/v1/preferences': () =>
        Response.json({ ...preferencesExample, doubles_offered: doubles }),
    })
    renderApp('/settings')
    const section = await screen.findByRole('region', { name: 'Preferences' })

    await waitFor(() =>
      expect(section.querySelector('p')?.textContent).toBe(said),
    )
  },
)
