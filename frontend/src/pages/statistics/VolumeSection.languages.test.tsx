import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { loggedIn, stubBackend } from '../../test/backend'
import {
  loadExample,
  powerCurveExample,
  thresholdsExample,
  volumeExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { figures } from '../../test/read'
import { renderApp } from '../../test/render'
import { weekBarsRoutes } from '../../test/statistics'

/** Volume in Portuguese and Spanish, from the made-up example. */

describe.each([
  {
    language: 'pt',
    heading: 'Volume',
    show: 'Mostrar',
    load: 'Carga',
    periods: ['12 semanas', '26 semanas', '1 ano'],
    fourWeeks: 'Quatro semanas',
    average:
      'Cada barra é a média por semana dessa semana e das três anteriores.',
    weekShown: 'Semana mostrada',
    week: 'Semana',
    day: '23 de nov. de 2026 (em andamento)',
    figures: {
      Bike: '55,0',
      Corrida: '0,0',
      Força: '0,0',
      Total: '55,0',
      Planejado: '280,0',
    },
    strength: 'Força',
    showTable: 'Mostrar como tabela',
    caption: 'Carga por semana e esporte',
    noActivity: 'Nenhuma atividade neste período.',
  },
  {
    language: 'es',
    heading: 'Volumen',
    show: 'Mostrar',
    load: 'Carga',
    periods: ['12 semanas', '26 semanas', '1 año'],
    fourWeeks: 'Cuatro semanas',
    average:
      'Cada barra es la media por semana de esa semana y de las tres anteriores.',
    weekShown: 'Semana mostrada',
    week: 'Semana',
    day: '23 nov 2026 (en curso)',
    figures: {
      Bici: '55,0',
      Carrera: '0,0',
      Fuerza: '0,0',
      Total: '55,0',
      Planificado: '280,0',
    },
    strength: 'Fuerza',
    showTable: 'Mostrar como tabla',
    caption: 'Carga por semana y deporte',
    noActivity: 'Ninguna actividad en este periodo.',
  },
] as const)('the volume in $language', (said) => {
  it('names its controls, the week shown and the table', async () => {
    const user = userEvent.setup()
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      'GET /api/v1/athlete/thresholds': () => Response.json(thresholdsExample),
      'GET /api/v1/stats/load?sport=all': () => Response.json(loadExample),
      'GET /api/v1/stats/power-curve': () => Response.json(powerCurveExample),
      ...weekBarsRoutes,
      'GET /api/v1/stats/volume?weeks=52': () =>
        Response.json({ ...volumeExample, sports: [] }),
    })
    renderApp('/statistics')
    const section = await screen.findByRole('region', { name: said.heading })

    const show = await within(section).findByRole('group', { name: said.show })
    await user.click(within(show).getByRole('radio', { name: said.load }))
    for (const name of said.periods) {
      expect(within(section).getByRole('radio', { name })).toBeInTheDocument()
    }
    expect(
      figures(within(section).getByRole('group', { name: said.weekShown })),
    ).toEqual({ [said.week]: said.day, ...said.figures })

    await user.click(
      within(section).getByRole('button', { name: said.showTable }),
    )
    expect(
      within(section).getByRole('table', { name: said.caption }),
    ).toBeInTheDocument()
    expect(
      within(section).getByRole('columnheader', { name: said.strength }),
    ).toBeInTheDocument()

    await user.click(
      within(section).getByRole('radio', { name: said.fourWeeks }),
    )
    expect(within(section).getByText(said.average)).toBeInTheDocument()

    await user.click(
      within(section).getByRole('radio', { name: said.periods[2] }),
    )
    expect(await within(section).findByText(said.noActivity)).toBeVisible()
  })
})
