import { within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { PowerCurveCheck, RidesCheck } from '../../api/stats'
import { curveCheckExample, dataCheckExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { cells, heads } from '../../test/read'
import { openCheck } from '../../test/statistics'
import { wordsNow } from '../../words/catalog'
import { ridesCheckWords } from './ridesCheckWords'

/** The data check of the rides, and of their power curve, in Portuguese and Spanish. */

const DATA_CHECK = 'GET /api/v1/stats/data-check'
const CURVE_CHECK = 'GET /api/v1/stats/data-check/power-curve'

/** The space that Spanish puts before a percent sign. */
const NB = '\u00a0'

/** Looks for a text with its spaces as they are, which a query otherwise makes plain. */
const asWritten = { normalizer: (text: string) => text }

const [first, second] = curveCheckExample.rides_outside

describe.each([
  {
    language: 'pt',
    heading: 'Conferência dos dados: pedais',
    lede: 'A carga condiz quando a diferença em relação à do Intervals.icu não passa de 3% ou de 2 pontos, o que for maior, e 95% dos pedais precisam condizer. A potência normalizada condiz quando a diferença não passa de 1 W, com a nossa arredondada para watts inteiros, como a do Intervals.icu; ela é contada, e nada é exigido dela.',
    whoseFtp:
      'Cada carga aqui é calculada com o FTP que o Intervals.icu usou, para que o que se compara seja a fórmula.',
    anotherFtp: [
      'Nenhum pedal comparado usa outro FTP seu.',
      '1 pedal comparado usa outro FTP seu nas outras telas.',
      '2 pedais comparados usam outro FTP seu nas outras telas.',
    ],
    counts: 'Pedais que condizem com o Intervals.icu',
    load: ['Carga', '2 de 3 pedais Não cumpre'],
    power: ['Potência normalizada', '2 de 3 pedais'],
    oneRide: '1 de 1 pedal Cumpre',
    outside: 'Pedais fora da tolerância',
    all: 'Todos os pedais comparados',
    showAll: ['Mostrar 1 pedal', 'Mostrar todos os 3 pedais'],
    showOutside: 'Mostrar só os pedais fora da tolerância',
    heads: [
      'Dia',
      'Pedal',
      'Diferença de carga',
      'Diferença de potência',
      'Carga',
      'Intervals.icu',
      'Potência normalizada',
      'Intervals.icu',
    ],
    untitled: [
      '23 de nov. de 2026',
      'Pedal sem título',
      '0,0',
      '0 W',
      '62,0',
      '62',
      '198 W',
      '198 W',
    ],
    noneYet: 'Ainda não há nenhum pedal para comparar.',
    noneOutside: 'Nenhum pedal está fora da tolerância.',

    curve: 'Curva de potência',
    curveLede:
      'A melhor potência de cada lado em todos os pedais, nas cinco durações que a conferência examina. A do Intervals.icu é pedida a ele aqui, por isso esta parte carrega separadamente.',
    curveVerdict: 'Curva de potência em comparação com a do Intervals.icu',
    verdict: ['Diferença de até 1% em todas as durações', 'Não cumpre'],
    met: 'Cumpre',
    curveCaption: 'Melhor potência em todos os pedais',
    curveHeads: [
      'Duração',
      'Nosso valor',
      'Intervals.icu',
      'Diferença',
      'Diferença de até 1%',
      'Pedais com diferença de até 1%',
    ],
    curveRows: [
      ['5 s', '781 W', '781 W', '+0,3 W', 'Sim', '40 de 40'],
      ['20 min', '262 W', '268 W', '−5,6 W', 'Não', '34 de 35'],
      ['1 h', 'Nada para comparar', '', '', '', '0 de 0'],
    ],
    values: 'Valores fora da tolerância',
    valueHeads: [
      'Dia',
      'Pedal',
      'Duração',
      'Diferença',
      'Nosso valor',
      'Intervals.icu',
    ],
    noValue: 'Nenhum pedal está fora da tolerância em nenhuma duração.',
    setAside: [
      '1 pedal foi deixado de lado: parte da potência dele foi sinalizada. Nossa curva conta essa parte como ausência de potência e o Intervals.icu a mantém, por isso as duas diferem de propósito.',
      '2 pedais foram deixados de lado: parte da potência deles foi sinalizada. Nossa curva conta essa parte como ausência de potência e o Intervals.icu a mantém, por isso as duas diferem de propósito.',
    ],
    setAsideCaption: 'Pedais deixados de lado',
    setAsideHeads: ['Dia', 'Pedal', 'Duração', 'Nosso valor', 'Intervals.icu'],
  },
  {
    language: 'es',
    heading: 'Comprobación de datos: sesiones en bici',
    lede: `La carga concuerda cuando la diferencia respecto a la de Intervals.icu no pasa del 3${NB}% o de 2 puntos, lo que sea mayor, y el 95${NB}% de las sesiones en bici tiene que concordar. La potencia normalizada concuerda cuando la diferencia no pasa de 1 W, con la nuestra redondeada a vatios enteros, como la de Intervals.icu; se cuenta, y no se le exige nada.`,
    whoseFtp:
      'Cada carga se calcula aquí con el FTP que usó Intervals.icu, para que lo que se compare sea la fórmula.',
    anotherFtp: [
      'Ninguna sesión en bici comparada usa otro FTP tuyo.',
      '1 sesión en bici comparada usa otro FTP tuyo en las demás pantallas.',
      '2 sesiones en bici comparadas usan otro FTP tuyo en las demás pantallas.',
    ],
    counts: 'Sesiones en bici que concuerdan con Intervals.icu',
    load: ['Carga', '2 de 3 sesiones en bici No cumple'],
    power: ['Potencia normalizada', '2 de 3 sesiones en bici'],
    oneRide: '1 de 1 sesión en bici Cumple',
    outside: 'Sesiones en bici fuera de la tolerancia',
    all: 'Todas las sesiones en bici comparadas',
    showAll: ['Mostrar 1 sesión en bici', 'Mostrar las 3 sesiones en bici'],
    showOutside: 'Mostrar solo las sesiones en bici fuera de la tolerancia',
    heads: [
      'Día',
      'Sesión en bici',
      'Diferencia de carga',
      'Diferencia de potencia',
      'Carga',
      'Intervals.icu',
      'Potencia normalizada',
      'Intervals.icu',
    ],
    untitled: [
      '23 nov 2026',
      'Sesión en bici sin título',
      '0,0',
      '0 W',
      '62,0',
      '62',
      '198 W',
      '198 W',
    ],
    noneYet: 'Aún no hay ninguna sesión en bici que comparar.',
    noneOutside: 'Ninguna sesión en bici está fuera de la tolerancia.',

    curve: 'Curva de potencia',
    curveLede:
      'La mejor potencia de cada lado en todas las sesiones en bici, en las cinco duraciones que mira la comprobación. La de Intervals.icu se le pide aquí, por eso esta parte se carga por separado.',
    curveVerdict: 'Curva de potencia comparada con la de Intervals.icu',
    verdict: [
      `Diferencia de hasta un 1${NB}% en todas las duraciones`,
      'No cumple',
    ],
    met: 'Cumple',
    curveCaption: 'Mejor potencia en todas las sesiones en bici',
    curveHeads: [
      'Duración',
      'Nuestro valor',
      'Intervals.icu',
      'Diferencia',
      `Diferencia de hasta un 1${NB}%`,
      `Sesiones en bici con una diferencia de hasta un 1${NB}%`,
    ],
    curveRows: [
      ['5 s', '781 W', '781 W', '+0,3 W', 'Sí', '40 de 40'],
      ['20 min', '262 W', '268 W', '−5,6 W', 'No', '34 de 35'],
      ['1 h', 'Nada que comparar', '', '', '', '0 de 0'],
    ],
    values: 'Valores fuera de la tolerancia',
    valueHeads: [
      'Día',
      'Sesión en bici',
      'Duración',
      'Diferencia',
      'Nuestro valor',
      'Intervals.icu',
    ],
    noValue:
      'Ninguna sesión en bici está fuera de la tolerancia en ninguna duración.',
    setAside: [
      '1 sesión en bici se dejó de lado: se señaló parte de su potencia. Nuestra curva cuenta esa parte como ausencia de potencia e Intervals.icu la conserva, por eso las dos difieren a propósito.',
      '2 sesiones en bici se dejaron de lado: se señaló parte de su potencia. Nuestra curva cuenta esa parte como ausencia de potencia e Intervals.icu la conserva, por eso las dos difieren a propósito.',
    ],
    setAsideCaption: 'Sesiones en bici dejadas de lado',
    setAsideHeads: [
      'Día',
      'Sesión en bici',
      'Duración',
      'Nuestro valor',
      'Intervals.icu',
    ],
  },
] as const)('the data check of the rides in $language', (said) => {
  const open = async (
    rides: Partial<RidesCheck> = {},
    curve: Partial<PowerCurveCheck> = {},
  ) =>
    within(
      await openCheck(said.language, said.heading, {
        [DATA_CHECK]: () =>
          Response.json({
            ...dataCheckExample,
            rides: { ...dataCheckExample.rides, ...rides },
          }),
        [CURVE_CHECK]: () => Response.json({ ...curveCheckExample, ...curve }),
      }),
    )

  it('names what agrees, the rides outside and all of them', async () => {
    const user = userEvent.setup()
    const section = await open()

    const counts = within(
      await section.findByRole('group', { name: said.counts }),
    )
    for (const [name, value] of [said.load, said.power]) {
      expect(counts.getByText(name).nextElementSibling?.textContent).toBe(value)
    }
    for (const text of [said.lede, said.whoseFtp, said.anotherFtp[1]]) {
      expect(section.getByText(text, asWritten)).toBeInTheDocument()
    }
    expect(heads(section.getByRole('table', { name: said.outside }))).toEqual(
      said.heads,
    )

    await user.click(section.getByRole('button', { name: said.showAll[1] }))
    expect(cells(section.getByRole('table', { name: said.all }), 2)).toEqual(
      said.untitled,
    )
    expect(
      section.getByRole('button', { name: said.showOutside }),
    ).toBeInTheDocument()
  })

  it('says one ride as one, and that none is outside', async () => {
    const section = await open({
      load: { compared: 1, agreeing: 1, met: true },
      rides: [dataCheckExample.rides.rides[2]!],
    })

    expect(await section.findByText(said.noneOutside)).toBeInTheDocument()
    expect(
      section.getByRole('button', { name: said.showAll[0] }),
    ).toBeInTheDocument()
    const counts = within(section.getByRole('group', { name: said.counts }))
    expect(counts.getByText(said.load[0]).nextElementSibling?.textContent).toBe(
      said.oneRide,
    )
  })

  it('says so when there is no ride to compare yet', async () => {
    const section = await open({ rides: [] })

    expect(await section.findByText(said.noneYet)).toBeInTheDocument()
  })

  it('says how many rides use another FTP: none, one and more', () => {
    speaking(said.language)

    expect([0, 1, 2].map(wordsNow(ridesCheckWords).onAnotherFtp)).toEqual(
      said.anotherFtp,
    )
  })

  it('names the power curve, its verdict and the values outside', async () => {
    const section = await open()

    expect(
      section.getByRole('heading', { level: 4, name: said.curve }),
    ).toBeInTheDocument()
    expect(section.getByText(said.curveLede)).toBeInTheDocument()
    const verdict = within(
      await section.findByRole('group', { name: said.curveVerdict }),
    )
    expect(verdict.getByRole('term').textContent).toBe(said.verdict[0])
    expect(verdict.getByRole('definition').textContent).toBe(said.verdict[1])
    const curve = section.getByRole('table', { name: said.curveCaption })
    expect(heads(curve)).toEqual(said.curveHeads)
    expect([0, 3, 4].map((row) => cells(curve, row))).toEqual(said.curveRows)
    expect(heads(section.getByRole('table', { name: said.values }))).toEqual(
      said.valueHeads,
    )
  })

  it.each([
    ['one ride', [first!], 0],
    ['two rides', [first!, second!], 1],
  ] as const)(
    'says that %s set aside, and that no value is outside',
    async (_, rides, sentence) => {
      const section = await open(
        {},
        {
          met: true,
          rides_outside: [],
          rides_set_aside: [...rides],
        },
      )

      expect(
        await section.findByText(said.setAside[sentence]),
      ).toBeInTheDocument()
      expect(section.getByText(said.noValue)).toBeInTheDocument()
      expect(
        within(
          section.getByRole('group', { name: said.curveVerdict }),
        ).getByRole('definition').textContent,
      ).toBe(said.met)
      expect(
        heads(section.getByRole('table', { name: said.setAsideCaption })),
      ).toEqual(said.setAsideHeads)
    },
  )
})
