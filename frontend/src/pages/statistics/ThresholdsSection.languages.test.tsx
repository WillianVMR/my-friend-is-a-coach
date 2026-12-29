import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { ThresholdSource } from '../../api/thresholds'
import { stubBackend } from '../../test/backend'
import { thresholdsExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { cells, figures, heads, lines } from '../../test/read'
import { renderApp } from '../../test/render'
import { statisticsRoutes } from '../../test/statistics'

/** The thresholds over time in Portuguese and Spanish. */

const THRESHOLDS = 'GET /api/v1/athlete/thresholds'

/** The example, the bike's FTP in force from `source`. */
const ftpFrom = (source: ThresholdSource) => ({
  ...thresholdsExample,
  thresholds: thresholdsExample.thresholds.map((one) =>
    one.sport === 'bike' && one.kind === 'ftp'
      ? { ...one, in_force: { ...one.in_force!, source } }
      : one,
  ),
})

describe.each([
  {
    language: 'pt',
    heading: 'Limiares ao longo do tempo',
    lede: 'Cada valor de um limiar que você confirmou, do primeiro até hoje. Um valor fica em vigor do primeiro dia dele até o valor seguinte.',
    threshold: 'Limiar',
    offered: [
      'FTP da bike',
      'LTHR da bike',
      'Ritmo de limiar da corrida',
      'LTHR da corrida',
      'CSS da natação',
      'LTHR da natação',
    ],
    valueShown: 'Valor mostrado',
    figures: {
      Dia: '1 de dez. de 2026, hoje',
      'FTP da bike': '250 W',
      'Em vigor a partir de': '10 de nov. de 2026',
      Origem: 'Valor do Intervals.icu',
    },
    chart: 'Valor mostrado no gráfico',
    spoken:
      '1 de dez. de 2026, hoje: 250 W, valor do Intervals.icu, em vigor desde 10 de nov. de 2026',
    spokenFirst: '1 de set. de 2026: 240 W, valor digitado à mão',
    back: 'Voltar a hoje',
    showTable: 'Mostrar como tabela',
    caption: 'FTP da bike, cada valor confirmado',
    heads: ['Em vigor a partir de', 'Valor', 'Origem', 'Confirmado em'],
    row: [
      '1 de set. de 2026',
      '240 W',
      'Valor digitado à mão',
      '2 de set. de 2026',
    ],
    estimated: 'Valor da nossa estimativa',
    css: 'CSS da natação',
    cssValue: '1:38,5/100 m',
    faster: 'Um ritmo mais rápido fica mais acima, como um FTP mais alto.',
    nothingYet:
      'Ainda não há nada para mostrar. Importe primeiro seu histórico do Intervals.icu e depois defina seus limiares na tela Configurações.',
    noneConfirmed:
      'Ainda não há nenhum limiar confirmado. Os limiares são definidos na tela Configurações.',
    link: 'tela Configurações',
  },
  {
    language: 'es',
    heading: 'Umbrales a lo largo del tiempo',
    lede: 'Cada valor de un umbral que confirmaste, desde el primero hasta hoy. Un valor está vigente desde su primer día hasta el valor siguiente.',
    threshold: 'Umbral',
    offered: [
      'FTP de la bici',
      'LTHR de la bici',
      'Ritmo umbral de la carrera a pie',
      'LTHR de la carrera a pie',
      'CSS de la natación',
      'LTHR de la natación',
    ],
    valueShown: 'Valor mostrado',
    figures: {
      Día: '1 dic 2026, hoy',
      'FTP de la bici': '250 W',
      'Vigente a partir de': '10 nov 2026',
      Origen: 'Valor de Intervals.icu',
    },
    chart: 'Valor mostrado en el gráfico',
    spoken:
      '1 dic 2026, hoy: 250 W, valor de Intervals.icu, vigente desde el 10 nov 2026',
    spokenFirst: '1 sept 2026: 240 W, valor introducido a mano',
    back: 'Volver a hoy',
    showTable: 'Mostrar como tabla',
    caption: 'FTP de la bici, cada valor confirmado',
    heads: ['Vigente a partir de', 'Valor', 'Origen', 'Confirmado el'],
    row: ['1 sept 2026', '240 W', 'Valor introducido a mano', '2 sept 2026'],
    estimated: 'Valor de nuestra estimación',
    css: 'CSS de la natación',
    cssValue: '1:38,5/100 m',
    faster: 'Un ritmo más rápido queda más arriba, como un FTP más alto.',
    nothingYet:
      'Aún no hay nada que mostrar. Importa primero tu historial de Intervals.icu y después define tus umbrales en la pantalla Configuración.',
    noneConfirmed:
      'Aún no hay ningún umbral confirmado. Los umbrales se definen en la pantalla Configuración.',
    link: 'pantalla Configuración',
  },
] as const)('the thresholds over time in $language', (said) => {
  async function open(thresholds: unknown = thresholdsExample) {
    speaking(said.language)
    stubBackend({
      ...statisticsRoutes(said.language),
      [THRESHOLDS]: () => Response.json(thresholds),
    })
    renderApp('/statistics')
    return within(await screen.findByRole('region', { name: said.heading }))
  }

  it('names its choice, the value shown, the chart and the table', async () => {
    const user = userEvent.setup()
    const section = await open()

    const chart = await section.findByRole('slider', { name: said.chart })
    expect(section.getByText(said.lede)).toBeInTheDocument()
    const choice = section.getByRole('group', { name: said.threshold })
    expect(
      within(choice)
        .getAllByRole('radio')
        .map((radio) => radio.closest('label')?.textContent),
    ).toEqual(said.offered)
    // Every name is there once: two alike would be one of the object's.
    const shown = section.getByRole('group', { name: said.valueShown })
    expect(within(shown).getAllByRole('term')).toHaveLength(4)
    expect(figures(shown)).toEqual(said.figures)
    expect(chart).toHaveAttribute('aria-valuetext', said.spoken)
    expect(lines(chart)).toEqual([said.offered[0]])

    chart.focus()
    await user.keyboard('{Home}')
    expect(chart).toHaveAttribute('aria-valuetext', said.spokenFirst)
    await user.click(section.getByRole('button', { name: said.back }))
    expect(chart).toHaveAttribute('aria-valuetext', said.spoken)

    await user.click(section.getByRole('button', { name: said.showTable }))
    const table = section.getByRole('table', { name: said.caption })
    expect(heads(table)).toEqual(said.heads)
    expect(cells(table, 1)).toEqual(said.row)

    await user.click(within(choice).getByRole('radio', { name: said.css }))
    expect(section.getByText(said.faster)).toBeInTheDocument()
    expect(
      figures(section.getByRole('group', { name: said.valueShown }))[said.css],
    ).toBe(said.cssValue)
  })

  it('says that a value came from our estimate', async () => {
    const section = await open(ftpFrom('estimated'))

    expect(await section.findByText(said.estimated)).toBeInTheDocument()
  })

  it.each([
    ['nothing was imported', { today: null, thresholds: [] }, said.nothingYet],
    [
      'none is confirmed',
      {
        ...thresholdsExample,
        thresholds: thresholdsExample.thresholds.map((one) => ({
          ...one,
          in_force: null,
          earlier: [],
        })),
      },
      said.noneConfirmed,
    ],
  ])('says so when %s, and leads to Settings', async (_, answer, sentence) => {
    const section = await open(answer)

    const link = await section.findByRole('link', { name: said.link })
    expect(link).toHaveAttribute('href', '/settings#thresholds')
    expect(link.closest('p')?.textContent).toBe(sentence)
  })
})
