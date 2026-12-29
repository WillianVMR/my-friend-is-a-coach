import { within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { HeartRateCheck } from '../../api/stats'
import { dataCheckExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { cells, heads } from '../../test/read'
import { asWritten, openCheck } from '../../test/statistics'
import { wordsNow } from '../../words/catalog'
import { heartRateCheckWords } from './heartRateCheckWords'

/** The data check of the heart-rate loads in Portuguese and Spanish. */

const DATA_CHECK = 'GET /api/v1/stats/data-check'

/** The space that Spanish puts before a percent sign. */
const NB = '\u00a0'

describe.each([
  {
    language: 'pt',
    heading: 'Conferência dos dados: carga por frequência cardíaca',
    lede: 'Em cada atividade com uma carga por frequência cardíaca do Intervals.icu, essa carga é comparada com a nossa. Nossa fórmula usa o LTHR e as frequências cardíacas máxima e em repouso que o Intervals.icu registrou na atividade, para que o que se compara seja a fórmula. A carga condiz quando a diferença em relação à do Intervals.icu não passa de 3% ou de 2 pontos, o que for maior. O resultado é contado, sem exigência de um mínimo.',
    noWeighting:
      'Nada é comparado até que a ponderação da frequência cardíaca seja definida em Configurações.',
    otherHeartRates: [
      'Nenhuma atividade comparada usa outro LTHR seu ou outra frequência cardíaca máxima sua.',
      '1 atividade comparada usa outro LTHR seu ou outra frequência cardíaca máxima sua.',
      '2 atividades comparadas usam outro LTHR seu ou outra frequência cardíaca máxima sua.',
    ],
    counts: 'Cargas por frequência cardíaca que condizem com o Intervals.icu',
    groups: [
      'Pedais com potência',
      'Pedais ao ar livre',
      'Corridas',
      'Treinos de natação',
      'Outras atividades',
    ],
    counted: '1 de 2 com diferença de até 3% ou 2 pontos',
    noneCounted: [
      'Nenhum pedal com potência comparado',
      'Nenhum pedal ao ar livre comparado',
      'Nenhuma corrida comparada',
      'Nenhum treino de natação comparado',
      'Nenhuma outra atividade comparada',
    ],
    outside: 'Cargas por frequência cardíaca fora da tolerância',
    all: 'Todas as cargas por frequência cardíaca comparadas',
    showAll: ['Mostrar 1 atividade', 'Mostrar todas as 5 atividades'],
    showOutside: 'Mostrar só as atividades fora da tolerância',
    heads: [
      'Dia',
      'Atividade',
      'Diferença de carga',
      'Carga',
      'Intervals.icu, por frequência cardíaca',
      'Tipo',
    ],
    kinds: [
      ['Pedal sem título', 'Pedal com potência'],
      ['Pedal sem título', 'Pedal ao ar livre'],
      ['Corrida sem título', 'Corrida'],
      ['Treino de natação sem título', 'Natação'],
      ['Atividade sem título', 'Outra'],
    ],
    noneYet:
      'Ainda não há nenhuma atividade com carga por frequência cardíaca do Intervals.icu para comparar.',
    noneOutside: 'Nenhuma atividade está fora da tolerância.',
  },
  {
    language: 'es',
    heading: 'Comprobación de datos: carga por frecuencia cardíaca',
    lede: `En cada actividad con una carga por frecuencia cardíaca de Intervals.icu, esa carga se compara con la nuestra. Nuestra fórmula usa el LTHR y las frecuencias cardíacas máxima y en reposo que Intervals.icu registró en la actividad, para que lo que se compare sea la fórmula. La carga concuerda cuando la diferencia respecto a la de Intervals.icu no pasa del 3${NB}% o de 2 puntos, lo que sea mayor. El resultado se cuenta, sin exigir un mínimo.`,
    noWeighting:
      'No se compara nada hasta que la ponderación de la frecuencia cardíaca esté definida en Configuración.',
    otherHeartRates: [
      'Ninguna actividad comparada usa otro LTHR tuyo u otra frecuencia cardíaca máxima tuya.',
      '1 actividad comparada usa otro LTHR tuyo u otra frecuencia cardíaca máxima tuya.',
      '2 actividades comparadas usan otro LTHR tuyo u otra frecuencia cardíaca máxima tuya.',
    ],
    counts: 'Cargas por frecuencia cardíaca que concuerdan con Intervals.icu',
    groups: [
      'Sesiones en bici con potencia',
      'Salidas en bici al aire libre',
      'Sesiones de carrera',
      'Sesiones de natación',
      'Otras actividades',
    ],
    counted: `1 de 2 con una diferencia de hasta un 3${NB}% o 2 puntos`,
    noneCounted: [
      'Ninguna sesión en bici con potencia comparada',
      'Ninguna salida en bici al aire libre comparada',
      'Ninguna sesión de carrera comparada',
      'Ninguna sesión de natación comparada',
      'Ninguna otra actividad comparada',
    ],
    outside: 'Cargas por frecuencia cardíaca fuera de la tolerancia',
    all: 'Todas las cargas por frecuencia cardíaca comparadas',
    showAll: ['Mostrar 1 actividad', 'Mostrar las 5 actividades'],
    showOutside: 'Mostrar solo las actividades fuera de la tolerancia',
    heads: [
      'Día',
      'Actividad',
      'Diferencia de carga',
      'Carga',
      'Intervals.icu, por frecuencia cardíaca',
      'Tipo',
    ],
    kinds: [
      ['Sesión en bici sin título', 'Sesión en bici con potencia'],
      ['Sesión en bici sin título', 'Salida en bici al aire libre'],
      ['Sesión de carrera sin título', 'Carrera'],
      ['Sesión de natación sin título', 'Natación'],
      ['Actividad sin título', 'Otra'],
    ],
    noneYet:
      'Aún no hay ninguna actividad con carga por frecuencia cardíaca de Intervals.icu que comparar.',
    noneOutside: 'Ninguna actividad está fuera de la tolerancia.',
  },
] as const)('the data check of the heart-rate loads in $language', (said) => {
  const open = async (check: Partial<HeartRateCheck> = {}) =>
    within(
      await openCheck(said.language, said.heading, {
        [DATA_CHECK]: () =>
          Response.json({
            ...dataCheckExample,
            heart_rate: { ...dataCheckExample.heart_rate, ...check },
          }),
      }),
    )
  const [agrees, differs] = dataCheckExample.heart_rate.activities
  const none = { compared: 0, agreeing: 0 }

  it('names what agrees, the loads outside and every kind of activity', async () => {
    const user = userEvent.setup()
    const kinds = [
      'ride_with_power',
      'outdoor_ride',
      'run',
      'swim',
      'other',
    ] as const
    const section = await open({
      activities: kinds.map((group) => ({
        ...differs!,
        intervals_id: group,
        name: null,
        group,
      })),
    })

    const counts = within(
      await section.findByRole('group', { name: said.counts }),
    )
    expect(counts.getAllByRole('term').map((name) => name.textContent)).toEqual(
      said.groups,
    )
    expect(
      counts.getByText(said.groups[1]).nextElementSibling?.textContent,
    ).toBe(said.counted)
    for (const text of [said.lede, said.otherHeartRates[1]]) {
      expect(section.getByText(text, asWritten)).toBeInTheDocument()
    }
    expect(heads(section.getByRole('table', { name: said.outside }))).toEqual(
      said.heads,
    )

    await user.click(section.getByRole('button', { name: said.showAll[1] }))
    const all = section.getByRole('table', { name: said.all })
    expect(
      kinds.map((_, row) => {
        const [, name, , , , kind] = cells(all, row)
        return [name, kind]
      }),
    ).toEqual(said.kinds)
    expect(cells(all).slice(2, 5)).toEqual(['+3,6', '18,6', '15,0'])
    expect(
      section.getByRole('button', { name: said.showOutside }),
    ).toBeInTheDocument()
  })

  it('says one activity as one, and that none is outside', async () => {
    const section = await open({ activities: [agrees!] })

    expect(await section.findByText(said.noneOutside)).toBeInTheDocument()
    expect(
      section.getByRole('button', { name: said.showAll[0] }),
    ).toBeInTheDocument()
  })

  it('says so when there is none to compare yet, group by group', async () => {
    const section = await open({
      rides_with_power: none,
      outdoor_rides: none,
      runs: none,
      swims: none,
      others: none,
      activities: [],
    })

    expect(await section.findByText(said.noneYet)).toBeInTheDocument()
    expect(
      within(section.getByRole('group', { name: said.counts }))
        .getAllByRole('definition')
        .map((value) => value.textContent),
    ).toEqual(said.noneCounted)
  })

  it('says what is missing while no weighting is set', async () => {
    const section = await open({ weighting_set: false, activities: [] })

    expect(await section.findByText(said.noWeighting)).toBeInTheDocument()
  })

  it('says how many use other heart rates: none, one and more', () => {
    speaking(said.language)

    expect(
      [0, 1, 2].map(wordsNow(heartRateCheckWords).onOtherHeartRates),
    ).toEqual(said.otherHeartRates)
  })
})
