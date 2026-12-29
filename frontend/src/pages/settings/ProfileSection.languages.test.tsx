import { screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import { stubBackend } from '../../test/backend'
import { profileExample } from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'

/** The two numbers that mark a workout, in Portuguese and Spanish. The values are made up. */

it.each([
  {
    language: 'pt',
    heading: 'Perfil',
    fields: [
      'Contar um treino como no calor a partir de, °C',
      'Contar um treino como em altitude a partir de, m',
    ],
    hint: 'Deixe um campo vazio para não usar nenhum valor. A temperatura marca só pedais e corridas ao ar livre, a altitude marca qualquer treino, e você pode marcar qualquer treino manualmente na página dele. Uma marca não altera nenhum número dos seus treinos.',
  },
  {
    language: 'es',
    heading: 'Perfil',
    fields: [
      'Contar un entrenamiento como con calor desde, °C',
      'Contar un entrenamiento como en altitud desde, m',
    ],
    hint: 'Deja un campo vacío para no usar ningún valor. La temperatura marca solo sesiones en bici y de carrera al aire libre, la altitud marca cualquier entrenamiento, y puedes marcar a mano cualquier entrenamiento en su página. Una marca no cambia ningún número de tu entrenamiento.',
  },
] as const)('names the two numbers in $language', async (said) => {
  speaking(said.language)
  stubBackend({
    ...settingsRoutes(),
    ...accountLanguageRoutes(said.language),
    'GET /api/v1/athlete': () =>
      Response.json({
        ...profileExample,
        hot_from_c: 28,
        altitude_from_m: 1800,
      }),
  })
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: said.heading })

  const fields = await within(section).findAllByRole('spinbutton')
  expect(fields).toHaveLength(2)
  said.fields.forEach((name, index) => {
    expect(fields[index]).toHaveAccessibleName(name)
    expect(fields[index]).toHaveValue([28, 1800][index])
    expect(fields[index]).toHaveAccessibleDescription(said.hint)
  })
})
