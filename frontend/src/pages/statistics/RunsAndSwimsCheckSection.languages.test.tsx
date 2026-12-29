import { within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { RunsAndSwimsCheck } from '../../api/stats'
import { dataCheckExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { cells, heads } from '../../test/read'
import { asWritten, openCheck } from '../../test/statistics'
import { wordsNow } from '../../words/catalog'
import { runsAndSwimsCheckWords } from './runsAndSwimsCheckWords'

/** The data check of the runs and swims in Portuguese and Spanish. */

const DATA_CHECK = 'GET /api/v1/stats/data-check'

/** The space that Spanish puts before a percent sign. */
const NB = '\u00a0'

describe.each([
  {
    language: 'pt',
    heading: 'Conferência dos dados: corrida e natação',
    lede: 'A carga de cada treino de corrida ou de natação é comparada com a carga por ritmo do Intervals.icu. Nossa fórmula usa o ritmo de limiar que o Intervals.icu registrou no treino, para que o que se compara seja a fórmula. A carga condiz quando a diferença em relação à do Intervals.icu não passa de 3% ou de 2 pontos, o que for maior. O resultado é contado, sem exigência de um mínimo.',
    trainingLoad:
      'A carga de treino do Intervals.icu para corrida e natação é calculada a partir da frequência cardíaca, uma fórmula diferente, por isso não é ela que se compara aqui.',
    anotherThreshold: [
      'Nenhum treino de corrida ou de natação comparado usa outro ritmo de limiar ou CSS seu.',
      '1 treino de corrida ou de natação comparado usa outro ritmo de limiar ou CSS seu.',
      '2 treinos de corrida e de natação comparados usam outro ritmo de limiar ou CSS seu.',
    ],
    counts: 'Treinos de corrida e de natação que condizem com o Intervals.icu',
    counted: [
      ['Corridas', '0 de 1 com diferença de até 3% ou 2 pontos'],
      ['Treinos de natação', '2 de 2 com diferença de até 3% ou 2 pontos'],
    ],
    noneCounted: [
      'Nenhuma corrida comparada',
      'Nenhum treino de natação comparado',
    ],
    outside: 'Treinos de corrida e de natação fora da tolerância',
    all: 'Todos os treinos de corrida e de natação comparados',
    showAll: [
      'Mostrar 1 treino de corrida ou de natação',
      'Mostrar todos os 3 treinos de corrida e de natação',
    ],
    showOutside:
      'Mostrar só os treinos de corrida e de natação fora da tolerância',
    heads: [
      'Dia',
      'Atividade',
      'Diferença de carga',
      'Carga',
      'Intervals.icu, por ritmo',
      'Esporte',
    ],
    run: [
      '28 de nov. de 2026',
      'Corrida sem título',
      '+4,2',
      '48,2',
      '44,0',
      'Corrida',
    ],
    swim: [
      '24 de nov. de 2026',
      'Treino de natação sem título',
      '+1,5',
      '33,5',
      '32,0',
      'Natação',
    ],
    noneYet:
      'Ainda não há nenhum treino de corrida ou de natação para comparar.',
    noneOutside:
      'Nenhum treino de corrida ou de natação está fora da tolerância.',
  },
  {
    language: 'es',
    heading: 'Comprobación de datos: carrera y natación',
    lede: `La carga de cada sesión de carrera o de natación se compara con la carga por ritmo de Intervals.icu. Nuestra fórmula usa el ritmo umbral que Intervals.icu registró en la sesión, para que lo que se compare sea la fórmula. La carga concuerda cuando la diferencia respecto a la de Intervals.icu no pasa del 3${NB}% o de 2 puntos, lo que sea mayor. El resultado se cuenta, sin exigir un mínimo.`,
    trainingLoad:
      'La carga de entrenamiento de Intervals.icu para carrera y natación se calcula a partir de la frecuencia cardíaca, una fórmula distinta, por eso no es la que se compara aquí.',
    anotherThreshold: [
      'Ninguna sesión de carrera o de natación comparada usa otro ritmo umbral o CSS tuyo.',
      '1 sesión de carrera o de natación comparada usa otro ritmo umbral o CSS tuyo.',
      '2 sesiones de carrera y de natación comparadas usan otro ritmo umbral o CSS tuyo.',
    ],
    counts:
      'Sesiones de carrera y de natación que concuerdan con Intervals.icu',
    counted: [
      [
        'Sesiones de carrera',
        `0 de 1 con una diferencia de hasta un 3${NB}% o 2 puntos`,
      ],
      [
        'Sesiones de natación',
        `2 de 2 con una diferencia de hasta un 3${NB}% o 2 puntos`,
      ],
    ],
    noneCounted: [
      'Ninguna sesión de carrera comparada',
      'Ninguna sesión de natación comparada',
    ],
    outside: 'Sesiones de carrera y de natación fuera de la tolerancia',
    all: 'Todas las sesiones de carrera y de natación comparadas',
    showAll: [
      'Mostrar 1 sesión de carrera o de natación',
      'Mostrar las 3 sesiones de carrera y de natación',
    ],
    showOutside:
      'Mostrar solo las sesiones de carrera y de natación fuera de la tolerancia',
    heads: [
      'Día',
      'Actividad',
      'Diferencia de carga',
      'Carga',
      'Intervals.icu, por ritmo',
      'Deporte',
    ],
    run: [
      '28 nov 2026',
      'Sesión de carrera sin título',
      '+4,2',
      '48,2',
      '44,0',
      'Carrera',
    ],
    swim: [
      '24 nov 2026',
      'Sesión de natación sin título',
      '+1,5',
      '33,5',
      '32,0',
      'Natación',
    ],
    noneYet: 'Aún no hay ninguna sesión de carrera o de natación que comparar.',
    noneOutside:
      'Ninguna sesión de carrera o de natación está fuera de la tolerancia.',
  },
] as const)('the data check of the runs and swims in $language', (said) => {
  const open = async (check: Partial<RunsAndSwimsCheck> = {}) =>
    within(
      await openCheck(said.language, said.heading, {
        [DATA_CHECK]: () =>
          Response.json({
            ...dataCheckExample,
            runs_and_swims: { ...dataCheckExample.runs_and_swims, ...check },
          }),
      }),
    )
  const { activities } = dataCheckExample.runs_and_swims
  const none = { compared: 0, agreeing: 0 }

  it('names what agrees, the activities outside and all of them', async () => {
    const user = userEvent.setup()
    const section = await open({
      activities: activities.map((one) =>
        one.sport === 'run' ? { ...one, name: null } : one,
      ),
    })

    const counts = within(
      await section.findByRole('group', { name: said.counts }),
    )
    for (const [name, value] of said.counted) {
      expect(counts.getByText(name).nextElementSibling?.textContent).toBe(value)
    }
    for (const text of [
      said.lede,
      said.trainingLoad,
      said.anotherThreshold[1],
    ]) {
      expect(section.getByText(text, asWritten)).toBeInTheDocument()
    }
    const outside = section.getByRole('table', { name: said.outside })
    expect(heads(outside)).toEqual(said.heads)
    expect(cells(outside)).toEqual(said.run)

    await user.click(section.getByRole('button', { name: said.showAll[1] }))
    expect(cells(section.getByRole('table', { name: said.all }), 2)).toEqual(
      said.swim,
    )
    expect(
      section.getByRole('button', { name: said.showOutside }),
    ).toBeInTheDocument()
  })

  it('says one as one, and that none is outside', async () => {
    const section = await open({ activities: [activities[1]!] })

    expect(await section.findByText(said.noneOutside)).toBeInTheDocument()
    expect(
      section.getByRole('button', { name: said.showAll[0] }),
    ).toBeInTheDocument()
  })

  it('says so when there is none to compare yet', async () => {
    const section = await open({ runs: none, swims: none, activities: [] })

    expect(await section.findByText(said.noneYet)).toBeInTheDocument()
    for (const text of said.noneCounted) {
      expect(section.getByText(text)).toBeInTheDocument()
    }
  })

  it('says how many use another threshold: none, one and more', () => {
    speaking(said.language)

    expect(
      [0, 1, 2].map(wordsNow(runsAndSwimsCheckWords).onAnotherThreshold),
    ).toEqual(said.anotherThreshold)
  })
})
