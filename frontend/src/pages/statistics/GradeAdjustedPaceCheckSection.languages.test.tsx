import { within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { GradeAdjustedPaceCheck } from '../../api/stats'
import { dataCheckExample } from '../../test/examples'
import { cells, heads } from '../../test/read'
import { asWritten, openCheck } from '../../test/statistics'

/** The data check of the grade-adjusted pace in Portuguese and Spanish. */

const DATA_CHECK = 'GET /api/v1/stats/data-check'

/** The space that Spanish puts before a percent sign. */
const NB = '\u00a0'

describe.each([
  {
    language: 'pt',
    heading: 'Conferência dos dados: ritmo ajustado à inclinação',
    lede: 'Cada corrida ao ar livre é comparada com o ritmo ajustado à inclinação do Intervals.icu: o nosso é o ritmo da corrida dividido pelo nosso fator de inclinação. Os ritmos condizem quando a diferença em relação ao do Intervals.icu não passa de 2%. Quando uma corrida traz a carga por ritmo do Intervals.icu, nossa fórmula usa o ritmo de limiar que o Intervals.icu registrou nela, uma vez com a distância registrada e outra com a distância ajustada pelo nosso fator de inclinação; as cargas condizem quando a diferença em relação à do Intervals.icu não passa de 3% ou de 2 pontos, o que for maior. O resultado é contado, sem exigência de um mínimo.',
    counts:
      'Corridas com ritmo ajustado à inclinação que condizem com o Intervals.icu',
    counted: [
      ['Ritmos', '1 de 2 com diferença de até 2%'],
      [
        'Cargas com a distância registrada',
        '0 de 1 com diferença de até 3% ou 2 pontos',
      ],
      [
        'Cargas com a distância ajustada pelo nosso fator',
        '1 de 1 com diferença de até 3% ou 2 pontos',
      ],
    ],
    noneCounted: [
      'Nenhum ritmo comparado',
      'Nenhuma carga comparada',
      'Nenhuma carga comparada',
    ],
    outside: 'Corridas fora de alguma tolerância',
    all: 'Todas as corridas comparadas',
    showAll: ['Mostrar 1 corrida', 'Mostrar todas as 2 corridas'],
    showOutside: 'Mostrar só as corridas fora de alguma tolerância',
    heads: [
      'Dia',
      'Corrida',
      'Diferença de ritmo',
      'Diferença de até 2%',
      'Fator de inclinação',
      'Nosso valor',
      'Intervals.icu',
      'Carga por ritmo do Intervals.icu',
      'Carga, distância registrada',
      'Carga, distância ajustada pelo nosso fator',
    ],
    full: [
      '26 de nov. de 2026',
      'Corrida sem título',
      '−1,5 s/km',
      'Sim',
      '1,04',
      '4:48,5/km',
      '4:50/km',
      '63,4',
      '58,2',
      '62,9',
    ],
    bare: [
      'Sem valor',
      'Sem resultado',
      '1,07',
      '5:08,5/km',
      'Nenhum',
      'Nenhuma',
      'Nenhuma',
      'Nenhuma',
    ],
    noneYet: 'Ainda não há nenhuma corrida para comparar.',
    noneOutside: 'Nenhuma corrida está fora de nenhuma tolerância.',
  },
  {
    language: 'es',
    heading: 'Comprobación de datos: ritmo ajustado a la pendiente',
    lede: `Cada sesión de carrera al aire libre se compara con el ritmo ajustado a la pendiente de Intervals.icu: el nuestro es el ritmo de la sesión dividido por nuestro factor de pendiente. Los ritmos concuerdan cuando la diferencia respecto al de Intervals.icu no pasa del 2${NB}%. Cuando una sesión trae la carga por ritmo de Intervals.icu, nuestra fórmula usa el ritmo umbral que Intervals.icu registró en ella, una vez con la distancia registrada y otra con la distancia ajustada por nuestro factor de pendiente; las cargas concuerdan cuando la diferencia respecto a la de Intervals.icu no pasa del 3${NB}% o de 2 puntos, lo que sea mayor. El resultado se cuenta, sin exigir un mínimo.`,
    counts:
      'Sesiones de carrera con ritmo ajustado a la pendiente que concuerdan con Intervals.icu',
    counted: [
      ['Ritmos', `1 de 2 con una diferencia de hasta un 2${NB}%`],
      [
        'Cargas con la distancia registrada',
        `0 de 1 con una diferencia de hasta un 3${NB}% o 2 puntos`,
      ],
      [
        'Cargas con la distancia ajustada por nuestro factor',
        `1 de 1 con una diferencia de hasta un 3${NB}% o 2 puntos`,
      ],
    ],
    noneCounted: [
      'Ningún ritmo comparado',
      'Ninguna carga comparada',
      'Ninguna carga comparada',
    ],
    outside: 'Sesiones de carrera fuera de alguna tolerancia',
    all: 'Todas las sesiones de carrera comparadas',
    showAll: [
      'Mostrar 1 sesión de carrera',
      'Mostrar las 2 sesiones de carrera',
    ],
    showOutside:
      'Mostrar solo las sesiones de carrera fuera de alguna tolerancia',
    heads: [
      'Día',
      'Sesión de carrera',
      'Diferencia de ritmo',
      `Diferencia de hasta un 2${NB}%`,
      'Factor de pendiente',
      'Nuestro valor',
      'Intervals.icu',
      'Carga por ritmo de Intervals.icu',
      'Carga, distancia registrada',
      'Carga, distancia ajustada por nuestro factor',
    ],
    full: [
      '26 nov 2026',
      'Sesión de carrera sin título',
      '−1,5 s/km',
      'Sí',
      '1,04',
      '4:48,5/km',
      '4:50/km',
      '63,4',
      '58,2',
      '62,9',
    ],
    bare: [
      'Sin valor',
      'Sin resultado',
      '1,07',
      '5:08,5/km',
      'Ninguno',
      'Ninguna',
      'Ninguna',
      'Ninguna',
    ],
    noneYet: 'Aún no hay ninguna sesión de carrera que comparar.',
    noneOutside: 'Ninguna sesión de carrera está fuera de ninguna tolerancia.',
  },
] as const)(
  'the data check of the grade-adjusted pace in $language',
  (said) => {
    const open = async (check: Partial<GradeAdjustedPaceCheck> = {}) =>
      within(
        await openCheck(said.language, said.heading, {
          [DATA_CHECK]: () =>
            Response.json({
              ...dataCheckExample,
              grade_adjusted_pace: {
                ...dataCheckExample.grade_adjusted_pace,
                ...check,
              },
            }),
        }),
      )
    const [hilly, long] = dataCheckExample.grade_adjusted_pace.runs
    const none = { compared: 0, agreeing: 0 }

    it('names what agrees, the runs outside and all of them', async () => {
      const user = userEvent.setup()
      const section = await open({
        runs: [
          { ...hilly!, name: null },
          {
            ...long!,
            intervals_grade_adjusted_pace: null,
            pace_difference: null,
            pace_agrees: null,
          },
        ],
      })

      const counts = within(
        await section.findByRole('group', { name: said.counts }),
      )
      for (const [name, value] of said.counted) {
        expect(counts.getByText(name).nextElementSibling?.textContent).toBe(
          value,
        )
      }
      expect(section.getByText(said.lede, asWritten)).toBeInTheDocument()
      const outside = section.getByRole('table', { name: said.outside })
      expect(heads(outside)).toEqual(said.heads)
      expect(cells(outside)).toEqual(said.full)

      await user.click(section.getByRole('button', { name: said.showAll[1] }))
      const all = section.getByRole('table', { name: said.all })
      expect(cells(all, 1).slice(2)).toEqual(said.bare)
      expect(
        section.getByRole('button', { name: said.showOutside }),
      ).toBeInTheDocument()
    })

    it('says one run as one, and that none is outside', async () => {
      const section = await open({
        runs: [{ ...hilly!, load_on_recorded_distance_agrees: true }],
      })

      expect(await section.findByText(said.noneOutside)).toBeInTheDocument()
      expect(
        section.getByRole('button', { name: said.showAll[0] }),
      ).toBeInTheDocument()
    })

    it('says so when there is no run to compare yet', async () => {
      const section = await open({
        paces: none,
        loads_on_recorded_distance: none,
        loads_on_graded_distance: none,
        runs: [],
      })

      expect(await section.findByText(said.noneYet)).toBeInTheDocument()
      expect(
        within(section.getByRole('group', { name: said.counts }))
          .getAllByRole('definition')
          .map((value) => value.textContent),
      ).toEqual(said.noneCounted)
    })
  },
)
