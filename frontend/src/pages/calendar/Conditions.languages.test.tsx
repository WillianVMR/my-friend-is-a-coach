import { screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { ActivityConditions } from '../../api/types'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import {
  activityConditionsExample,
  activityExample,
  activityFileExample,
  activityGarminExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'

/** The conditions of a workout, in Portuguese and Spanish. Every value is made up. */

async function part(
  language: 'pt' | 'es',
  name: string,
  conditions: ActivityConditions,
) {
  speaking(language)
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...accountLanguageRoutes(language),
    ...coachOffRoutes,
    [`GET /api/v1/activities/${activityExample.id}`]: () =>
      Response.json({ ...activityExample, conditions }),
    ...besideAnActivity(activityExample.id),
  })
  renderApp(`/calendar/activity/${activityExample.id}`)
  const region = await screen.findByRole('region', { name })
  return {
    said: within(region)
      .getAllByRole('paragraph')
      .map((one) => one.textContent.trim()),
    buttons: within(region)
      .getAllByRole('button')
      .map((one) => one.textContent),
    field: within(region).getByRole('spinbutton'),
  }
}

it('says them in Portuguese', async () => {
  const { said, buttons, field } = await part(
    'pt',
    'Condições',
    activityConditionsExample,
  )
  expect(said).toEqual([
    'Temperatura: 24 °C, segundo o registro meteorológico. Altitude média: 2.350 m.',
    'Marcado como treino no calor: o calor é um dos motivos que você deu em “Como foi”.',
    'Você marcou como treino em altitude.',
    'Uma marca não altera nenhum número dos seus treinos.',
  ])
  expect(buttons).toEqual([
    'Remover a marca de calor',
    'Remover a marca de altitude',
    'Salvar a temperatura',
  ])
  expect(field).toHaveAccessibleName('Temperatura que você mediu, °C')
})

it('says them in Spanish', async () => {
  const { said, buttons, field } = await part(
    'es',
    'Condiciones',
    activityFileExample.conditions,
  )
  expect(said).toEqual([
    'Temperatura: 31 °C, como la escribiste. Altitud media: 748 m.',
    'Lo marcaste como entrenamiento con calor.',
    'Una marca no cambia ningún número de tu entrenamiento.',
  ])
  expect(buttons).toEqual([
    'Quitar la marca de calor',
    'Marcar como entrenamiento en altitud',
    'Guardar la temperatura',
    'Quitar esta temperatura',
  ])
  expect(field).toHaveAccessibleName('Temperatura que mediste, °C')
})

it.each([
  [
    'pt',
    'Condições',
    'Temperatura: 26 °C, segundo o dispositivo. Altitude média: 748 m.',
    'Um dispositivo mede o próprio calor, não o do ar.',
    'Você removeu a marca de calor.',
  ],
  [
    'es',
    'Condiciones',
    'Temperatura: 26 °C, según el dispositivo. Altitud media: 748 m.',
    'Un dispositivo mide su propio calor, no el del aire.',
    'Quitaste la marca de calor.',
  ],
] as const)(
  "says a device's warmth and a removed mark in %s",
  async (language, name, ...sentences) => {
    const { said } = await part(
      language,
      name,
      activityGarminExample.conditions,
    )
    expect(said.slice(0, 3)).toEqual(sentences)
  },
)

it.each([
  [
    'pt',
    'Condições',
    'Marcado como treino no calor: a temperatura atinge o valor que você definiu em Configurações.',
    'Marcado como treino em altitude: a altitude média atinge o valor que você definiu em Configurações.',
  ],
  [
    'es',
    'Condiciones',
    'Marcado como entrenamiento con calor: la temperatura alcanza el valor que definiste en Configuración.',
    'Marcado como entrenamiento en altitud: la altitud media alcanza el valor que definiste en Configuración.',
  ],
] as const)(
  "says the marks of the athlete's two numbers in %s",
  async (language, name, ...sentences) => {
    const mark = { marked: true, by: 'number', removed: false } as const
    const { said } = await part(language, name, {
      ...activityConditionsExample,
      hot: mark,
      at_altitude: mark,
    })
    expect(said.slice(1, 3)).toEqual(sentences)
  },
)
