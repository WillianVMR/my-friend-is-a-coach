import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { CheckIn } from '../../api/types'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import { checkInRoute, fuelAlone, givenWithFuel } from '../../test/checkIn'
import { coachOffRoutes } from '../../test/coach'
import { activityExample, planSessionExample } from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'

/** What was taken during a workout, in Portuguese and Spanish. The numbers are made up. */

const ID = activityExample.id

const SAID = [
  {
    language: 'pt',
    lines: [
      'Consumido: 1.050 g, o que dá 700 g por hora.',
      'Planejado: de 30 a 60 g por hora.',
      'Intestino: 2 de 10, leve.',
      'Remover sua resposta também remove o que você registrou.',
    ],
    change: 'Alterar',
    group: 'O que você consumiu',
    grams: 'Carboidratos, em gramas',
    gut: 'Como seu intestino ficou',
    guts: ['0, sem sintomas', '1, leve', '5, grave', '10, precisei parar'],
    removeLogged: 'Remover o que você registrou',
    fuel: 'Alimentação no treino',
  },
  {
    language: 'es',
    lines: [
      'Tomado: 1050 g, es decir, 700 g por hora.',
      'Planificado: de 30 a 60 g por hora.',
      'Intestino: 2 de 10, leve.',
      'Quitar tu respuesta también quita lo que registraste.',
    ],
    change: 'Modificar',
    group: 'Lo que tomaste',
    grams: 'Carbohidratos, en gramos',
    gut: 'Cómo sentiste el intestino',
    guts: ['0, sin síntomas', '1, leve', '5, grave', '10, tuve que parar'],
    removeLogged: 'Quitar lo que registraste',
    fuel: 'Alimentación en el entrenamiento',
  },
] as const

const LOTS: CheckIn = {
  ...givenWithFuel,
  fuel: {
    ...givenWithFuel.fuel,
    answer: { carbs_g: 1050, gut: 2 },
    taken_g_per_hour: 700,
  },
}

function open(language: 'pt' | 'es', checkIn: CheckIn, page: string) {
  speaking(language)
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...accountLanguageRoutes(language),
    ...coachOffRoutes,
    [`GET /api/v1/activities/${ID}`]: () => Response.json(activityExample),
    [`GET /api/v1/plan/sessions/${planSessionExample.id}`]: () =>
      Response.json(planSessionExample),
    ...besideAnActivity(ID),
    ...checkInRoute(ID, checkIn),
  })
  renderApp(page)
}

it.each(SAID)(
  'says what was taken and asks for it in $language',
  async (said) => {
    const user = userEvent.setup()
    open(said.language, LOTS, `/calendar/activity/${ID}`)

    for (const line of said.lines) {
      expect(await screen.findByText(line)).toBeInTheDocument()
    }
    await user.click(screen.getByRole('button', { name: said.change }))
    const group = within(screen.getByRole('group', { name: said.group }))
    expect(group.getByRole('spinbutton', { name: said.grams })).toHaveValue(
      1050,
    )
    const gut = within(group.getByRole('combobox', { name: said.gut }))
    for (const name of said.guts) {
      expect(gut.getByRole('option', { name })).toBeInTheDocument()
    }
  },
)

it.each(SAID)(
  'offers to remove what was logged in $language',
  async ({ language, removeLogged }) => {
    open(language, fuelAlone, `/calendar/activity/${ID}`)

    expect(
      await screen.findByRole('button', { name: removeLogged }),
    ).toBeInTheDocument()
  },
)

it.each(SAID)(
  'says it on the page of the planned session in $language',
  async ({ language, fuel, lines }) => {
    open(language, LOTS, `/calendar/planned/${planSessionExample.id}`)

    const part = await screen.findByRole('region', { name: fuel })
    expect(await within(part).findByText(lines[0])).toBeInTheDocument()
  },
)
