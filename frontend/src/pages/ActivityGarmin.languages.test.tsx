import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { besideAnActivity } from '../test/activityPage'
import { loggedIn, stubBackend } from '../test/backend'
import { coachOffRoutes } from '../test/coach'
import { activityGarminExample } from '../test/examples'
import { accountLanguageRoutes, speaking } from '../test/language'
import { renderApp } from '../test/render'

/** The page of an activity from Garmin in Portuguese and Spanish: what only it says. */

const SAID = [
  {
    language: 'pt',
    from: 'Do Garmin',
    noLoad:
      'Ainda sem carga. Um registro vindo do Garmin precisa dos seus próprios limiares. Uma carga por frequência cardíaca também precisa da sua ponderação e da frequência cardíaca em repouso do dia.',
    open: 'Ocultar este treino',
    question: 'Ocultar este treino? Ele não voltará do Garmin.',
    hide: 'Ocultar',
    keep: 'Manter',
  },
  {
    language: 'es',
    from: 'De Garmin',
    noLoad:
      'Todavía sin carga. Un registro procedente de Garmin necesita tus propios umbrales. Una carga por frecuencia cardíaca también necesita tu ponderación y la frecuencia cardíaca en reposo del día.',
    open: 'Ocultar este entrenamiento',
    question: '¿Ocultar este entrenamiento? No volverá desde Garmin.',
    hide: 'Ocultar',
    keep: 'Conservar',
  },
] as const

it.each(SAID)(
  'says in $language where it came from, what its load needs and what hiding it does',
  async (said) => {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      ...besideAnActivity(activityGarminExample.id),
      [`GET /api/v1/activities/${activityGarminExample.id}`]: () =>
        Response.json({
          ...activityGarminExample,
          load: null,
          load_source: null,
          hr_load: null,
          hr_load_counts: null,
        }),
    })
    renderApp(`/calendar/activity/${activityGarminExample.id}`)

    expect(await screen.findByText(said.from)).toBeInTheDocument()
    expect(screen.getByText(said.noLoad)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: said.open }))

    const question = screen.getByRole('group', { name: said.question })
    expect(
      within(question)
        .getAllByRole('button')
        .map((button) => button.textContent),
    ).toEqual([said.hide, said.keep])
  },
)
