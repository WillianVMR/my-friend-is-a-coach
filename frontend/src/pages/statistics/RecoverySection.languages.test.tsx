import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { loggedIn, stubBackend } from '../../test/backend'
import {
  loadExample,
  powerCurveExample,
  thresholdsExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { figures } from '../../test/read'
import { renderApp } from '../../test/render'
import { weekBarsRoutes } from '../../test/statistics'

/** The recovery signals in Portuguese and Spanish, from the made-up example. */

describe.each([
  {
    language: 'pt',
    heading: 'Sinais de recuperação',
    nightShown: 'Noite mostrada',
    periods: ['3 meses', '6 meses', '1 ano'],
    hrv: {
      Dia: '26 de nov. de 2026',
      HRV: '62 ms',
      'Média de 7 dias': '58,5 ms',
      'Sua faixa habitual': '53,3–64,5 ms',
    },
    range:
      'Cada ponto é uma noite, a linha é a média dos últimos 7 dias, e a área sombreada é a sua faixa habitual, com base nos 60 dias anteriores.',
    sleepName: 'Sono',
    sleep: {
      Dia: '26 de nov. de 2026',
      Sono: '7 h 51 min',
      'Média de 30 dias': '7 h 41 min',
      'Sono curto abaixo de': '6 h 11 min',
    },
    lines:
      'Cada ponto é uma noite, a linha de cima é a sua média dos 30 dias anteriores, e a linha de baixo fica 90 minutos abaixo dela.',
    showTable: 'Mostrar como tabela',
    caption: 'Sono por noite',
  },
  {
    language: 'es',
    heading: 'Señales de recuperación',
    nightShown: 'Noche mostrada',
    periods: ['3 meses', '6 meses', '1 año'],
    hrv: {
      Día: '26 nov 2026',
      HRV: '62 ms',
      'Media de 7 días': '58,5 ms',
      'Tu rango habitual': '53,3–64,5 ms',
    },
    range:
      'Cada punto es una noche, la línea es la media de los últimos 7 días, y el área sombreada es tu rango habitual, a partir de los 60 días anteriores.',
    sleepName: 'Sueño',
    sleep: {
      Día: '26 nov 2026',
      Sueño: '7 h 51 min',
      'Media de 30 días': '7 h 41 min',
      'Sueño corto por debajo de': '6 h 11 min',
    },
    lines:
      'Cada punto es una noche, la línea de arriba es tu media de los 30 días anteriores, y la línea de abajo queda 90 minutos por debajo de ella.',
    showTable: 'Mostrar como tabla',
    caption: 'Sueño por noche',
  },
] as const)('the recovery signals in $language', (said) => {
  it('name their controls, the night shown, the lines and the table', async () => {
    const user = userEvent.setup()
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      'GET /api/v1/athlete/thresholds': () => Response.json(thresholdsExample),
      'GET /api/v1/stats/load?sport=all': () => Response.json(loadExample),
      'GET /api/v1/stats/power-curve': () => Response.json(powerCurveExample),
      ...weekBarsRoutes,
    })
    renderApp('/statistics')
    const held = within(
      await screen.findByRole('region', { name: said.heading }),
    )

    const shown = await held.findByRole('group', { name: said.nightShown })
    expect(figures(shown)).toEqual(said.hrv)
    expect(held.getByText(said.range)).toBeInTheDocument()
    for (const name of said.periods) {
      expect(held.getByRole('radio', { name })).toBeInTheDocument()
    }

    await user.click(held.getByRole('radio', { name: said.sleepName }))
    expect(figures(held.getByRole('group', { name: said.nightShown }))).toEqual(
      said.sleep,
    )
    expect(held.getByText(said.lines)).toBeInTheDocument()

    await user.click(held.getByRole('button', { name: said.showTable }))
    expect(held.getByRole('table', { name: said.caption })).toBeInTheDocument()
  })
})
