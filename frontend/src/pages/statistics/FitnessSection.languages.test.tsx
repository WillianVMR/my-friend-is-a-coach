import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { stubBackend } from '../../test/backend'
import { loadExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { cells, figures, heads, lines } from '../../test/read'
import { renderApp } from '../../test/render'
import { statisticsRoutes } from '../../test/statistics'

/** Fitness, fatigue and form in Portuguese and Spanish, and the name of the screen. */

const LOAD = 'GET /api/v1/stats/load?sport=all'

describe.each([
  {
    language: 'pt',
    screenName: 'Estatísticas',
    heading: 'Condicionamento, fadiga e forma',
    sport: 'Esporte',
    sports: ['Todos', 'Natação', 'Bike', 'Corrida', 'Outros'],
    period: 'Período',
    periods: ['3 meses', '6 meses', '1 ano', 'Tudo'],
    dayShown: 'Dia mostrado',
    figures: {
      Dia: '30 de nov. de 2026',
      Condicionamento: '43,2',
      Fadiga: '51,0',
      Forma: '−7,8',
      Rampa: '+2,1',
      Carga: '10,5',
    },
    chart: 'Dia mostrado no gráfico',
    spoken: '30 de nov. de 2026: condicionamento 43,2, fadiga 51,0, forma −7,8',
    lines: ['Condicionamento', 'Fadiga', 'Forma'],
    back: 'Voltar ao último dia',
    note: 'Até 30 de nov. de 2026, o dia da última sincronização. Sincronizar na tela Configurações',
    link: 'Sincronizar na tela Configurações',
    showTable: 'Mostrar como tabela',
    hideTable: 'Ocultar a tabela',
    caption: 'Condicionamento, fadiga e forma por dia',
    empty:
      'Ainda não há nada para mostrar. Importe primeiro seu histórico do Intervals.icu.',
  },
  {
    language: 'es',
    screenName: 'Estadísticas',
    heading: 'Condición física, fatiga y forma',
    sport: 'Deporte',
    sports: ['Todos', 'Natación', 'Bici', 'Carrera', 'Otros'],
    period: 'Periodo',
    periods: ['3 meses', '6 meses', '1 año', 'Todo'],
    dayShown: 'Día mostrado',
    figures: {
      Día: '30 nov 2026',
      'Condición física': '43,2',
      Fatiga: '51,0',
      Forma: '−7,8',
      Rampa: '+2,1',
      Carga: '10,5',
    },
    chart: 'Día mostrado en el gráfico',
    spoken: '30 nov 2026: condición física 43,2, fatiga 51,0, forma −7,8',
    lines: ['Condición física', 'Fatiga', 'Forma'],
    back: 'Volver al último día',
    note: 'Hasta el 30 nov 2026, el día de la última sincronización. Sincronizar en la pantalla Configuración',
    link: 'Sincronizar en la pantalla Configuración',
    showTable: 'Mostrar como tabla',
    hideTable: 'Ocultar la tabla',
    caption: 'Condición física, fatiga y forma por día',
    empty:
      'Aún no hay nada que mostrar. Importa primero tu historial de Intervals.icu.',
  },
] as const)('fitness, fatigue and form in $language', (said) => {
  it('names its controls, the day shown, the chart and the table', async () => {
    const user = userEvent.setup()
    speaking(said.language)
    stubBackend({
      ...statisticsRoutes(said.language),
      [LOAD]: () =>
        Response.json({
          ...loadExample,
          sports: ['all', 'swim', 'bike', 'run', 'other'],
        }),
    })
    renderApp('/statistics')

    expect(
      await screen.findByRole('heading', { level: 1, name: said.screenName }),
    ).toBeInTheDocument()
    const section = within(screen.getByRole('region', { name: said.heading }))
    const chart = await section.findByRole('slider', { name: said.chart })
    const choices = (label: string) =>
      within(section.getByRole('group', { name: label }))
        .getAllByRole('radio')
        .map((radio) => radio.closest('label')?.textContent)
    expect(choices(said.sport)).toEqual(said.sports)
    expect(choices(said.period)).toEqual(said.periods)
    // Every name is there once: two alike would be one of the object's.
    const shown = section.getByRole('group', { name: said.dayShown })
    expect(within(shown).getAllByRole('term')).toHaveLength(6)
    expect(figures(shown)).toEqual(said.figures)

    expect(chart).toHaveAttribute('aria-valuetext', said.spoken)
    expect(new Set(said.lines).size).toBe(3)
    expect(lines(chart).toSorted()).toEqual([...said.lines].toSorted())
    const link = section.getByRole('link', { name: said.link })
    expect(link.closest('p')).toHaveTextContent(said.note)

    chart.focus()
    await user.keyboard('{Home}')
    await user.click(section.getByRole('button', { name: said.back }))
    expect(chart).toHaveAttribute('aria-valuetext', said.spoken)

    await user.click(section.getByRole('button', { name: said.showTable }))
    const table = section.getByRole('table', { name: said.caption })
    expect(heads(table)).toEqual(Object.keys(said.figures))
    expect(cells(table)).toEqual(Object.values(said.figures))
    expect(
      section.getByRole('button', { name: said.hideTable }),
    ).toBeInTheDocument()
  })

  it('says that nothing has been imported yet', async () => {
    speaking(said.language)
    stubBackend({
      ...statisticsRoutes(said.language),
      [LOAD]: () =>
        Response.json({
          sport: 'all',
          sports: [],
          first_day: null,
          last_day: null,
          days: [],
        }),
    })
    renderApp('/statistics')

    const section = await screen.findByRole('region', { name: said.heading })
    expect(await within(section).findByText(said.empty)).toBeInTheDocument()
  })
})
