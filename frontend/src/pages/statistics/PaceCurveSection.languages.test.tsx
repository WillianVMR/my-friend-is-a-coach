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
import { renderApp } from '../../test/render'
import { weekBarsRoutes } from '../../test/statistics'

/** The pace curve, and the critical power under the power curve, in Portuguese and Spanish. */

describe.each([
  {
    language: 'pt',
    heading: 'Curva de ritmo',
    chart: 'Duração mostrada no gráfico de ritmo',
    spoken:
      '20 min. Últimos 90 dias: 4:08/km. 90 dias anteriores: Nenhuma tão longa. Todo o histórico: 4:08/km. Curva ajustada: 4:08/km',
    forms: ['Ajustado à inclinação', 'Como registrado'],
    reading:
      'A curva ajustada aos seus melhores esforços de 3 min a 30 min nos últimos 90 dias, com as subidas e descidas corrigidas, dá uma velocidade crítica de 4:17/km, com 172 m acima dela.',
    powerHeading: 'Curva de potência',
    power:
      'A curva ajustada aos seus melhores esforços de 5 min a 15 min nos últimos 90 dias dá uma potência crítica de 249 W, com 15,7 kJ de trabalho acima dela.',
    waiting:
      '2 corridas destes dias ainda aguardam o cálculo dos números e podem alterar o ritmo.',
    showTable: 'Mostrar como tabela',
    caption: 'Melhor ritmo por duração',
  },
  {
    language: 'es',
    heading: 'Curva de ritmo',
    chart: 'Duración mostrada en el gráfico de ritmo',
    spoken:
      '20 min. Últimos 90 días: 4:08/km. 90 días anteriores: Ninguna tan larga. Todo el historial: 4:08/km. Curva ajustada: 4:08/km',
    forms: ['Ajustado a la pendiente', 'Como se registró'],
    reading:
      'La curva ajustada a tus mejores esfuerzos de 3 min a 30 min en los últimos 90 días, con las subidas y bajadas corregidas, da una velocidad crítica de 4:17/km, con 172 m por encima de ella.',
    powerHeading: 'Curva de potencia',
    power:
      'La curva ajustada a tus mejores esfuerzos de 5 min a 15 min en los últimos 90 días da una potencia crítica de 249 W, con 15,7 kJ de trabajo por encima de ella.',
    waiting:
      '2 sesiones de carrera de estos días aún esperan el cálculo de sus números y pueden modificar el ritmo.',
    showTable: 'Mostrar como tabla',
    caption: 'Mejor ritmo por duración',
  },
] as const)('the pace curve in $language', (said) => {
  it('names its controls, the duration shown, the reading and the table', async () => {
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

    expect(
      await held.findByRole('slider', { name: said.chart }),
    ).toHaveAttribute('aria-valuetext', said.spoken)
    for (const name of said.forms) {
      expect(held.getByRole('radio', { name })).toBeInTheDocument()
    }
    expect(held.getByText(said.reading)).toBeInTheDocument()
    expect(held.getByText(said.waiting)).toBeInTheDocument()

    const power = screen.getByRole('region', { name: said.powerHeading })
    expect(await within(power).findByText(said.power)).toBeInTheDocument()

    await userEvent
      .setup()
      .click(held.getByRole('button', { name: said.showTable }))
    expect(held.getByRole('table', { name: said.caption })).toBeInTheDocument()
  })
})
