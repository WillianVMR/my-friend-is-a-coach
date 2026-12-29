import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { besideAnActivity } from '../test/activityPage'
import { loggedIn, stubBackend } from '../test/backend'
import { coachOffRoutes } from '../test/coach'
import { activityFileExample } from '../test/examples'
import { accountLanguageRoutes, speaking } from '../test/language'
import { renderApp } from '../test/render'

/** The page of an uploaded activity in Portuguese and Spanish: what only an upload says. */

const SAID = [
  {
    language: 'pt',
    from: 'De um arquivo que você enviou',
    noLoad:
      'Ainda sem carga. Um registro enviado por você precisa dos seus próprios limiares. Uma carga por frequência cardíaca também precisa da sua ponderação e da frequência cardíaca em repouso do dia.',
    open: 'Excluir este envio',
    question:
      'Excluir este envio? Ele será apagado daqui. Você pode enviar o arquivo de novo.',
    remove: 'Excluir',
    keep: 'Manter',
  },
  {
    language: 'es',
    from: 'De un archivo que subiste',
    noLoad:
      'Todavía sin carga. Un registro subido por ti necesita tus propios umbrales. Una carga por frecuencia cardíaca también necesita tu ponderación y la frecuencia cardíaca en reposo del día.',
    open: 'Eliminar este registro subido',
    question:
      '¿Eliminar este registro subido? Se borrará de aquí. Puedes volver a subir el archivo.',
    remove: 'Eliminar',
    keep: 'Conservar',
  },
] as const

it.each(SAID)(
  'says in $language where an upload came from, what its load needs and what removing it does',
  async (said) => {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      ...besideAnActivity(activityFileExample.id),
      [`GET /api/v1/activities/${activityFileExample.id}`]: () =>
        Response.json({
          ...activityFileExample,
          load: null,
          load_source: null,
          hr_load: null,
          hr_load_counts: null,
        }),
    })
    renderApp(`/calendar/activity/${activityFileExample.id}`)

    expect(await screen.findByText(said.from)).toBeInTheDocument()
    expect(screen.getByText(said.noLoad)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: said.open }))

    const question = screen.getByRole('group', { name: said.question })
    expect(
      within(question)
        .getAllByRole('button')
        .map((button) => button.textContent),
    ).toEqual([said.remove, said.keep])
  },
)
