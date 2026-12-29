import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { stubBackend } from '../../test/backend'
import { powerCurveExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { cells, heads, lines } from '../../test/read'
import { renderApp } from '../../test/render'
import { statisticsRoutes } from '../../test/statistics'

/** The power curve in Portuguese and Spanish. Its critical power is in the pace curve's test. */

const POWER_CURVE = 'GET /api/v1/stats/power-curve'

describe.each([
  {
    language: 'pt',
    heading: 'Curva de potência',
    lede: 'A maior potência que você manteve em cada duração, em watts, nos pedais com potência medida no rolo.',
    readout: 'Duração mostrada: 20 min',
    readoutHeads: ['', 'Melhor potência', 'Dia'],
    chart: 'Duração mostrada no gráfico',
    spoken:
      '20 min. Últimos 90 dias: 262 W. 90 dias anteriores: 250 W. Todo o histórico: 262 W. Curva ajustada: Fora do ajuste',
    spokenLongest:
      '2 h. Últimos 90 dias: nenhum pedal tão longo. 90 dias anteriores: nenhum pedal tão longo. Todo o histórico: 204 W. Curva ajustada: Fora do ajuste',
    periods: ['Últimos 90 dias', '90 dias anteriores', 'Todo o histórico'],
    fitted: 'Curva ajustada',
    none: 'Nenhum tão longo',
    rides:
      'Os últimos 90 dias terminam em 30 de nov. de 2026. Pedais com potência medida no rolo: 12 nos últimos 90 dias, 9 nos 90 anteriores, 40 no total.',
    showTable: 'Mostrar como tabela',
    caption: 'Melhor potência por duração',
    duration: 'Duração',
    noneYet: 'Ainda não há nenhum pedal com potência medida no rolo.',
    nothingYet:
      'Ainda não há nada para mostrar. Importe primeiro seu histórico do Intervals.icu.',
  },
  {
    language: 'es',
    heading: 'Curva de potencia',
    lede: 'La mayor potencia que mantuviste en cada duración, en vatios, en las sesiones en bici con potencia medida en el rodillo.',
    readout: 'Duración mostrada: 20 min',
    readoutHeads: ['', 'Mejor potencia', 'Día'],
    chart: 'Duración mostrada en el gráfico',
    spoken:
      '20 min. Últimos 90 días: 262 W. 90 días anteriores: 250 W. Todo el historial: 262 W. Curva ajustada: Fuera del ajuste',
    spokenLongest:
      '2 h. Últimos 90 días: ninguna sesión en bici tan larga. 90 días anteriores: ninguna sesión en bici tan larga. Todo el historial: 204 W. Curva ajustada: Fuera del ajuste',
    periods: ['Últimos 90 días', '90 días anteriores', 'Todo el historial'],
    fitted: 'Curva ajustada',
    none: 'Ninguna tan larga',
    rides:
      'Los últimos 90 días terminan el 30 nov 2026. Sesiones en bici con potencia medida en el rodillo: 12 en los últimos 90 días, 9 en los 90 anteriores, 40 en total.',
    showTable: 'Mostrar como tabla',
    caption: 'Mejor potencia por duración',
    duration: 'Duración',
    noneYet:
      'Aún no hay ninguna sesión en bici con potencia medida en el rodillo.',
    nothingYet:
      'Aún no hay nada que mostrar. Importa primero tu historial de Intervals.icu.',
  },
] as const)('the power curve in $language', (said) => {
  async function open(curve: unknown = powerCurveExample) {
    speaking(said.language)
    stubBackend({
      ...statisticsRoutes(said.language),
      [POWER_CURVE]: () => Response.json(curve),
    })
    renderApp('/statistics')
    return within(await screen.findByRole('region', { name: said.heading }))
  }

  it('names the duration shown, the periods, the chart and the table', async () => {
    const user = userEvent.setup()
    const section = await open()

    const chart = await section.findByRole('slider', { name: said.chart })
    expect(section.getByText(said.lede)).toBeInTheDocument()
    expect(heads(section.getByRole('table', { name: said.readout }))).toEqual(
      said.readoutHeads,
    )
    expect(chart).toHaveAttribute('aria-valuetext', said.spoken)
    const names = [...said.periods, said.fitted]
    expect(new Set(names).size).toBe(4)
    // The fitted curve is dots on an edge, not a line of its own.
    expect(lines(chart).toSorted()).toEqual([...said.periods].toSorted())
    expect(section.getByText(said.rides)).toBeInTheDocument()

    chart.focus()
    await user.keyboard('{End}')
    expect(chart).toHaveAttribute('aria-valuetext', said.spokenLongest)

    await user.click(section.getByRole('button', { name: said.showTable }))
    const table = section.getByRole('table', { name: said.caption })
    expect(heads(table)).toEqual([said.duration, ...names])
    expect(cells(table, table.querySelectorAll('tbody tr').length - 1)).toEqual(
      expect.arrayContaining(['2 h', said.none, '204 W']),
    )
  })

  it.each([
    [
      'no ride has trainer power',
      {
        ...powerCurveExample,
        curves: powerCurveExample.curves.map((one) => ({
          ...one,
          rides: 0,
          points: [],
        })),
        critical_power: null,
      },
      said.noneYet,
    ],
    [
      'nothing was imported',
      { today: null, curves: [], critical_power: null },
      said.nothingYet,
    ],
  ])('says so when %s', async (_, curve, sentence) => {
    const section = await open(curve)

    expect(await section.findByText(sentence)).toBeInTheDocument()
  })
})
