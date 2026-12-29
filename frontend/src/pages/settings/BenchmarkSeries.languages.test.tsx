import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { BenchmarkSeriesState } from '../../api/benchmarks'
import { stubBackend } from '../../test/backend'
import { noSeries } from '../../test/benchmarks'
import { benchmarkSeriesExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'

/** The benchmark ride's series in Portuguese and Spanish; the English is held by its own tests. */

const SAID = [
  {
    language: 'pt',
    heading: 'Série de referência',
    explained:
      'Uma série é o mesmo pedal de referência a cada poucas semanas, sempre com os mesmos watts, para que sua frequência cardíaca nessa potência possa ser comparada ao longo dos meses.',
    none: 'Nenhuma série de referência em andamento.',
    running:
      'Em andamento desde 12 de out. de 2026, a 175 W, a partir de um FTP de 250 W.',
    addItsRide:
      'Adicione o pedal da série a uma semana em Planejamento, com “Adicionar um treino”.',
    start: 'Iniciar uma série',
    startNew: 'Iniciar uma nova série',
    end: 'Encerrar a série',
    started: 'A série está em andamento.',
    ended: 'A série foi encerrada.',
    earlier: 'Séries anteriores',
    before:
      '1 de jun. de 2026 a 12 de out. de 2026, a 161 W, a partir de um FTP de 230 W',
  },
  {
    language: 'es',
    heading: 'Serie de referencia',
    explained:
      'Una serie es la misma sesión de referencia en bici cada pocas semanas, siempre a los mismos vatios, para poder comparar tu frecuencia cardíaca a esa potencia a lo largo de los meses.',
    none: 'No hay ninguna serie de referencia en curso.',
    running:
      'En curso desde el 12 oct 2026, a 175 W, a partir de un FTP de 250 W.',
    addItsRide:
      'Añade la sesión de la serie a una semana en Planificación, con “Añadir una sesión”.',
    start: 'Empezar una serie',
    startNew: 'Empezar una serie nueva',
    end: 'Terminar la serie',
    started: 'La serie está en curso.',
    ended: 'La serie ha terminado.',
    earlier: 'Series anteriores',
    before:
      'Del 1 jun 2026 al 12 oct 2026, a 161 W, a partir de un FTP de 230 W',
  },
] as const

describe.each(SAID)('the benchmark series in $language', (said) => {
  async function open(series: BenchmarkSeriesState, answer = series) {
    speaking(said.language)
    stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/benchmarks/series': () => Response.json(series),
      'POST /api/v1/benchmarks/series': () => Response.json(answer),
      'POST /api/v1/benchmarks/series/end': () => Response.json(answer),
    })
    renderApp('/settings')
    const block = within(
      await screen.findByRole('group', { name: said.heading }),
    )
    return { block, user: userEvent.setup() }
  }

  it('says what a series is, starts one and says it is running', async () => {
    const { block, user } = await open(noSeries, benchmarkSeriesExample)

    expect(block.getByText(said.explained)).toBeInTheDocument()
    expect(await block.findByText(said.none)).toBeInTheDocument()
    await user.click(block.getByRole('button', { name: said.start }))

    expect(await block.findByText(said.running)).toBeInTheDocument()
    expect(block.getByRole('status')).toHaveTextContent(said.started)
    expect(block.getByText(said.addItsRide)).toBeInTheDocument()
    expect(
      block.getByRole('button', { name: said.startNew }),
    ).toBeInTheDocument()
    expect(block.getByText(said.earlier)).toBeInTheDocument()
    expect(block.getByText(said.before)).toBeInTheDocument()
  })

  it('ends one', async () => {
    const { block, user } = await open(benchmarkSeriesExample, noSeries)

    await user.click(await block.findByRole('button', { name: said.end }))
    await waitFor(() =>
      expect(block.getByRole('status')).toHaveTextContent(said.ended),
    )
  })
})
