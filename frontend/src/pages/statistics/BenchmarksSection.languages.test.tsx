import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { stubBackend } from '../../test/backend'
import {
  allOffTheLine,
  benchmarksRoute,
  neverStarted,
} from '../../test/benchmarkPoints'
import { speaking } from '../../test/language'
import { cells, heads } from '../../test/read'
import { renderApp } from '../../test/render'
import { asWritten, statisticsRoutes } from '../../test/statistics'

/** The benchmark rides on Statistics in Portuguese and Spanish, from the made-up example. */

describe.each([
  {
    language: 'pt',
    heading: 'Pedais de referência',
    series: 'Série',
    names: ['175 W, desde 5 de out. de 2026', '168 W, até 5 de out. de 2026'],
    chart: 'Pedal mostrado no gráfico de frequência cardíaca',
    spoken:
      '5 de dez. de 2026. Frequência cardíaca: 133 bpm. Potência mantida: 176 W. Temperatura: 19 °C. Esforço: 4',
    decoupling: '5 de dez. de 2026. Desacoplamento: −0,4%',
    within:
      'Um pedal só fica na linha quando as duas metades da hora constante foram mantidas com uma diferença de no máximo 3% em relação aos watts da série.',
    effort:
      'Menos batimentos com os mesmos watts só são boa notícia quando o pedal não pareceu mais difícil.',
    showTable: 'Mostrar como tabela',
    ofNoSeries: 'Pedais de referência que não pertencem a nenhuma série',
    heads: [
      'Dia',
      'Frequência cardíaca',
      'Desacoplamento',
      'Potência mantida',
      'Temperatura',
      'Esforço',
      'Fora da linha',
    ],
    row: ['5 de dez. de 2026', '133 bpm', '−0,4%', '176 W', '19 °C', '4', ''],
    none: 'Ainda não há nenhuma série de referência. Iniciar uma em Configurações.',
    allOff:
      'Nenhum pedal de referência desta série está na linha. A tabela diz o motivo de cada um.',
  },
  {
    language: 'es',
    heading: 'Sesiones de referencia en bici',
    series: 'Serie',
    names: ['175 W, desde el 5 oct 2026', '168 W, hasta el 5 oct 2026'],
    chart: 'Sesión mostrada en el gráfico de frecuencia cardíaca',
    spoken:
      '5 dic 2026. Frecuencia cardíaca: 133 bpm. Potencia mantenida: 176 W. Temperatura: 19 °C. Esfuerzo: 4',
    decoupling: '5 dic 2026. Desacoplamiento: −0,4\u00a0%',
    within:
      'Una sesión solo está en la línea cuando las dos mitades de la hora constante se mantuvieron con una diferencia máxima del 3\u00a0% respecto a los vatios de la serie.',
    effort:
      'Menos latidos a los mismos vatios solo son buena noticia cuando la sesión no se sintió más dura.',
    showTable: 'Mostrar como tabla',
    ofNoSeries: 'Sesiones de referencia que no pertenecen a ninguna serie',
    heads: [
      'Día',
      'Frecuencia cardíaca',
      'Desacoplamiento',
      'Potencia mantenida',
      'Temperatura',
      'Esfuerzo',
      'Fuera de la línea',
    ],
    row: ['5 dic 2026', '133 bpm', '−0,4\u00a0%', '176 W', '19 °C', '4', ''],
    none: 'Aún no hay ninguna serie de referencia. Empezar una en Configuración.',
    allOff:
      'Ninguna sesión de referencia de esta serie está en la línea. La tabla dice el motivo de cada una.',
  },
] as const)('the benchmark rides in $language', (said) => {
  async function open(routes = {}) {
    speaking(said.language)
    stubBackend({ ...statisticsRoutes(said.language), ...routes })
    renderApp('/statistics')
    return within(await screen.findByRole('region', { name: said.heading }))
  }

  it('names the series, the charts, the sentences and the table', async () => {
    const held = await open()

    const charts = await held.findAllByRole('slider')
    expect(charts[0]).toHaveAccessibleName(said.chart)
    expect(charts[0]).toHaveAttribute('aria-valuetext', said.spoken)
    expect(charts[1]).toHaveAttribute('aria-valuetext', said.decoupling)
    expect(
      within(held.getByRole('combobox', { name: said.series }))
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual(said.names)
    expect(held.getByText(said.within, asWritten)).toBeInTheDocument()
    expect(held.getByText(said.effort)).toBeInTheDocument()

    await userEvent
      .setup()
      .click(held.getByRole('button', { name: said.showTable }))
    const [table] = held.getAllByRole('table')
    expect(heads(table!)).toEqual(said.heads)
    expect(cells(table!)).toEqual(said.row)
    expect(
      held.getByRole('table', { name: said.ofNoSeries }),
    ).toBeInTheDocument()
  })

  it('says that there is no series', async () => {
    const held = await open(benchmarksRoute(neverStarted))

    expect((await held.findByRole('link')).parentElement).toHaveTextContent(
      said.none,
    )
  })

  it('says that no ride is on the line', async () => {
    const held = await open(benchmarksRoute(allOffTheLine))

    expect(await held.findByText(said.allOff)).toBeInTheDocument()
  })
})
