import { screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import { stubBackend } from '../../test/backend'
import { conditionsLogExample, volumeExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { CONDITIONS_LOG, statisticsRoutes, VOLUME } from '../../test/statistics'
import { markedLine } from './marked'

/** The log of heat and altitude in Portuguese and Spanish. Every value is made up. */

const NOTHING_SET = { hot_from_c: null, altitude_from_m: null }

const SAID = [
  {
    language: 'pt',
    heading: 'Calor e altitude',
    numbers:
      'Um pedal ou uma corrida ao ar livre conta como treino no calor a partir de 28 °C, e qualquer treino conta como treino em altitude a partir de 1.800 m. Alterar os valores em Configurações',
    counts: [
      'Marcados como treino no calor: 2 nos últimos 14 dias, 3 nos últimos 28.',
      'Marcados como treino em altitude: 1 nos últimos 14 dias, 2 nos últimos 28.',
    ],
    heads: [
      'Dia',
      'Treino',
      'Esporte',
      'Marca',
      'Temperatura',
      'Altitude média',
    ],
    marks: [
      'No calor, pelo seu valor',
      'No calor, por “Como foi”',
      'Em altitude, pelo seu valor',
      'No calor, marcado por você',
      'Em altitude, marcado por você',
    ],
    temperatures: [
      '31 °C, segundo o dispositivo',
      '27 °C, segundo o registro meteorológico',
      '30 °C, como você digitou',
      '–',
    ],
    none: 'Nenhum treino marcado como treino no calor ou em altitude neste período.',
    noNumber:
      'Você não definiu um valor para o calor nem para a altitude, então nenhum treino é marcado por um valor. Definir os valores em Configurações',
    volume: 'Volume',
    marked: '2 marcados como treino no calor, 1 como treino em altitude.',
    one: '1 marcado como treino em altitude.',
  },
  {
    language: 'es',
    heading: 'Calor y altitud',
    numbers:
      'Una sesión en bici o de carrera al aire libre cuenta como entrenamiento con calor desde 28 °C, y cualquier entrenamiento cuenta como entrenamiento en altitud desde 1800 m. Cambiar los valores en Configuración',
    counts: [
      'Marcados como entrenamiento con calor: 2 en los últimos 14 días, 3 en los últimos 28.',
      'Marcados como entrenamiento en altitud: 1 en los últimos 14 días, 2 en los últimos 28.',
    ],
    heads: [
      'Día',
      'Entrenamiento',
      'Deporte',
      'Marca',
      'Temperatura',
      'Altitud media',
    ],
    marks: [
      'Con calor, por tu valor',
      'Con calor, por «Cómo fue»',
      'En altitud, por tu valor',
      'Con calor, marcado por ti',
      'En altitud, marcado por ti',
    ],
    temperatures: [
      '31 °C, según el dispositivo',
      '27 °C, según el registro meteorológico',
      '30 °C, como la escribiste',
      '–',
    ],
    none: 'Ningún entrenamiento marcado como entrenamiento con calor o en altitud en este periodo.',
    noNumber:
      'No definiste ningún valor para el calor ni para la altitud, así que ningún entrenamiento se marca por un valor. Definir los valores en Configuración',
    volume: 'Volumen',
    marked:
      '2 marcados como entrenamiento con calor, 1 como entrenamiento en altitud.',
    one: '1 marcado como entrenamiento en altitud.',
  },
] as const

it.each(SAID)('says the log in $language', async (said) => {
  speaking(said.language)
  stubBackend(statisticsRoutes(said.language))
  renderApp('/statistics')
  const held = within(await screen.findByRole('region', { name: said.heading }))

  const table = within(await held.findByRole('table'))
  const link = held
    .getAllByRole('link')
    .find((one) => one.getAttribute('href') === '/settings#profile')!
  expect(link.parentElement).toHaveTextContent(said.numbers)
  for (const line of said.counts) {
    expect(held.getByText(line)).toBeInTheDocument()
  }
  expect(
    table.getAllByRole('columnheader').map((head) => head.textContent),
  ).toEqual(said.heads)
  const rows = table.getAllByRole('row').slice(1)
  expect(
    rows.flatMap((row) =>
      [...row.querySelectorAll('span')].map((mark) => mark.textContent),
    ),
  ).toEqual(said.marks)
  expect(rows.map((row) => row.children[4]!.textContent)).toEqual(
    said.temperatures,
  )
})

it.each(SAID)(
  'says that there is none, and the marks of a week, in $language',
  async (said) => {
    speaking(said.language)
    stubBackend({
      ...statisticsRoutes(said.language),
      [CONDITIONS_LOG]: () =>
        Response.json({
          ...conditionsLogExample,
          ...NOTHING_SET,
          sessions: [],
        }),
      [VOLUME]: () =>
        Response.json({
          ...volumeExample,
          weeks: volumeExample.weeks.map((week) => ({
            ...week,
            marked: { hot: 2, at_altitude: 1 },
          })),
        }),
    })
    renderApp('/statistics')

    const none = await screen.findByText(said.none)
    const held = within(none.closest('section')!)
    expect(held.getByRole('link').parentElement).toHaveTextContent(
      said.noNumber,
    )
    const volume = within(
      await screen.findByRole('region', { name: said.volume }),
    )
    expect(await volume.findByText(said.marked)).toBeInTheDocument()
    expect(markedLine({ hot: 0, at_altitude: 1 })).toBe(said.one)
  },
)
