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

/** Intensity in Portuguese and Spanish, from the made-up example. */

describe.each([
  {
    language: 'pt',
    heading: 'Intensidade',
    countedBy: 'Contado por',
    heartRate: 'Frequência cardíaca',
    weekShown: 'Semana mostrada',
    says: [
      'Semana de 23 de nov. de 2026 (em andamento): bike por potência e corrida por ritmo',
      'Nada foi contado desta forma nesta semana.',
      'Não contado desta forma: 1 atividade sem potência registrada (1 h 0 min).',
    ],
    rows: [
      ['', 'Baixa', 'Moderada', 'Alta'],
      ['Planejado', '94,2%', '0%', '5,8%'],
      ['Alvo', '93%', '0%', '7%'],
      ['Faixa', '85–97%', '0–5%', '3–15%'],
    ],
    lines:
      'Baixa vai até 75% do FTP, até 88% da velocidade de limiar ou, na piscina, em ritmo mais lento que CSS + 6 s por 100 m. Alta fica acima de 100% do FTP, acima de 100% da velocidade de limiar ou, na piscina, em ritmo mais rápido que CSS + 0 s por 100 m.',
    fourWeeks: 'Quatro semanas',
    byHeartRate:
      'Quatro semanas até 29 de nov. de 2026 (em andamento): por frequência cardíaca',
    onIntervals:
      'Atividades contadas com um limiar do Intervals.icu, não com o seu: 3 de 11.',
    showTable: 'Mostrar como tabela',
    caption: 'Proporção do tempo em cada zona por semana',
  },
  {
    language: 'es',
    heading: 'Intensidad',
    countedBy: 'Contado por',
    heartRate: 'Frecuencia cardíaca',
    weekShown: 'Semana mostrada',
    says: [
      'Semana del 23 nov 2026 (en curso): bici por potencia y carrera por ritmo',
      'No se contó nada de esta forma esta semana.',
      'No contado de esta forma: 1 actividad sin potencia registrada (1 h 0 min).',
    ],
    rows: [
      ['', 'Baja', 'Moderada', 'Alta'],
      ['Planificado', '94,2 %', '0 %', '5,8 %'],
      ['Objetivo', '93 %', '0 %', '7 %'],
      ['Rango', '85–97 %', '0–5 %', '3–15 %'],
    ],
    lines:
      'Baja llega hasta el 75 % del FTP, hasta el 88 % de la velocidad umbral o, en la piscina, a un ritmo más lento que CSS + 6 s por 100 m. Alta queda por encima del 100 % del FTP, por encima del 100 % de la velocidad umbral o, en la piscina, a un ritmo más rápido que CSS + 0 s por 100 m.',
    fourWeeks: 'Cuatro semanas',
    byHeartRate:
      'Cuatro semanas hasta el 29 nov 2026 (en curso): por frecuencia cardíaca',
    onIntervals:
      'Actividades contadas con un umbral de Intervals.icu, no con el tuyo: 3 de 11.',
    showTable: 'Mostrar como tabla',
    caption: 'Proporción del tiempo en cada zona por semana',
  },
] as const)('the intensity in $language', (said) => {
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
    })
    renderApp('/statistics')
    const section = await screen.findByRole('region', { name: said.heading })
    const held = within(section)

    const shown = await held.findByRole('group', { name: said.weekShown })
    // The space before the sign in Spanish is one that does not break.
    const plain = (text: string) => text.replaceAll('\u00a0', ' ')
    const lines = () =>
      [...shown.querySelectorAll('p')].map((line) => plain(line.textContent))
    expect(lines()).toEqual(said.says)
    expect(
      within(shown)
        .getAllByRole('row')
        .map((row) => [...row.children].map((one) => plain(one.textContent))),
    ).toEqual(said.rows)
    expect(held.getByText(said.lines)).toBeInTheDocument()

    await user.click(
      within(held.getByRole('group', { name: said.countedBy })).getByRole(
        'radio',
        { name: said.heartRate },
      ),
    )
    await user.click(held.getByRole('radio', { name: said.fourWeeks }))
    expect(lines()[0]).toBe(said.byHeartRate)
    expect(lines()).toContain(said.onIntervals)

    await user.click(held.getByRole('button', { name: said.showTable }))
    expect(held.getByRole('table', { name: said.caption })).toBeInTheDocument()
  })
})
