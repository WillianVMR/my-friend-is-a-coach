import { within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { DataCheck } from '../../api/stats'
import { dataCheckExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { cells, heads, lines } from '../../test/read'
import { openCheck } from '../../test/statistics'
import { wordsNow } from '../../words/catalog'
import { dailyCheckWords } from './dailyCheckWords'

/** The data check of the days in Portuguese and Spanish. */

const DATA_CHECK = 'GET /api/v1/stats/data-check'

const withDaily = (daily: Partial<DataCheck['daily']>): DataCheck => ({
  ...dataCheckExample,
  daily: { ...dataCheckExample.daily, ...daily },
})

describe.each([
  {
    language: 'pt',
    heading: 'Conferência dos dados: condicionamento e fadiga',
    lede: 'Nossos números ao lado dos que o Intervals.icu calcula a partir dos mesmos treinos. Um dia condiz quando a diferença entre os dois não passa de 1,0, e todos os dias precisam condizer.',
    verdicts: 'Dias com diferença de até 1,0 em relação ao Intervals.icu',
    fitness: ['Condicionamento', '3 de 3 dias Cumpre'],
    fatigue: ['Fadiga', '2 de 3 dias Não cumpre'],
    notes: [
      'Os primeiros 90 dias do histórico não contam: os dois lados partem do zero e precisam de tempo para se aproximar.',
      '12 de 30 atividades trazem uma carga nossa. As outras trazem a do Intervals.icu, até que o esporte de cada uma tenha um modelo.',
      'O condicionamento e a fadiga aqui partem de cargas calculadas com o FTP que o Intervals.icu usou. No gráfico de condicionamento vale seu próprio FTP, nos dias em que há um em vigor, por isso os números daqui e os do gráfico podem diferir.',
      'Nosso valor menos o do Intervals.icu, dia a dia. A área sombreada é a tolerância.',
    ],
    dayShown: 'Dia mostrado: 30 de nov. de 2026',
    sides: ['', 'Nosso valor', 'Intervals.icu', 'Diferença'],
    side: ['Condicionamento', '43,2', '43,5', '−0,3'],
    chart: 'Dia mostrado no gráfico de diferenças',
    spoken:
      '30 de nov. de 2026, diferença em relação ao Intervals.icu: condicionamento −0,3, fadiga −0,5',
    back: 'Voltar ao último dia',
    outside: 'Dias fora da tolerância',
    heads: [
      'Dia',
      'Diferença de condicionamento',
      'Diferença de fadiga',
      'Condicionamento',
      'Intervals.icu',
      'Fadiga',
      'Intervals.icu',
    ],
    row: ['29 de nov. de 2026', '+0,4', '+2,1', '43,4', '43,0', '57,1', '55,0'],
    noneYet: 'Ainda não há nenhum dia para comparar.',
    noneOutside: 'Nenhum dia está fora da tolerância.',
    one: [
      'O primeiro dia do histórico não conta: os dois lados partem do zero e precisam de tempo para se aproximar.',
      '1 de 1 atividade traz uma carga nossa. As outras trazem a do Intervals.icu, até que o esporte de cada uma tenha um modelo.',
    ],
    oneDay: '1 de 1 dia Cumpre',
    noneOfOne: '0 de 1 atividade traz uma carga nossa.',
  },
  {
    language: 'es',
    heading: 'Comprobación de datos: condición física y fatiga',
    lede: 'Nuestros números junto a los que Intervals.icu calcula a partir de las mismas sesiones. Un día concuerda cuando la diferencia entre los dos no pasa de 1,0, y todos los días tienen que concordar.',
    verdicts: 'Días con una diferencia de hasta 1,0 respecto a Intervals.icu',
    fitness: ['Condición física', '3 de 3 días Cumple'],
    fatigue: ['Fatiga', '2 de 3 días No cumple'],
    notes: [
      'Los primeros 90 días del historial no cuentan: los dos lados parten de cero y necesitan tiempo para acercarse.',
      '12 de 30 actividades traen una carga nuestra. Las demás traen la de Intervals.icu, hasta que el deporte de cada una tenga un modelo.',
      'La condición física y la fatiga parten aquí de cargas calculadas con el FTP que usó Intervals.icu. En el gráfico de condición física vale tu propio FTP, en los días en que hay uno vigente, por eso los números de aquí y los del gráfico pueden diferir.',
      'Nuestro valor menos el de Intervals.icu, día a día. El área sombreada es la tolerancia.',
    ],
    dayShown: 'Día mostrado: 30 nov 2026',
    sides: ['', 'Nuestro valor', 'Intervals.icu', 'Diferencia'],
    side: ['Condición física', '43,2', '43,5', '−0,3'],
    chart: 'Día mostrado en el gráfico de diferencias',
    spoken:
      '30 nov 2026, diferencia respecto a Intervals.icu: condición física −0,3, fatiga −0,5',
    back: 'Volver al último día',
    outside: 'Días fuera de la tolerancia',
    heads: [
      'Día',
      'Diferencia de condición física',
      'Diferencia de fatiga',
      'Condición física',
      'Intervals.icu',
      'Fatiga',
      'Intervals.icu',
    ],
    row: ['29 nov 2026', '+0,4', '+2,1', '43,4', '43,0', '57,1', '55,0'],
    noneYet: 'Aún no hay ningún día que comparar.',
    noneOutside: 'Ningún día está fuera de la tolerancia.',
    one: [
      'El primer día del historial no cuenta: los dos lados parten de cero y necesitan tiempo para acercarse.',
      '1 de 1 actividad trae una carga nuestra. Las demás traen la de Intervals.icu, hasta que el deporte de cada una tenga un modelo.',
    ],
    oneDay: '1 de 1 día Cumple',
    noneOfOne: '0 de 1 actividad trae una carga nuestra.',
  },
] as const)('the data check of the days in $language', (said) => {
  const open = async (answer: DataCheck = dataCheckExample) =>
    within(
      await openCheck(said.language, said.heading, {
        [DATA_CHECK]: () => Response.json(answer),
      }),
    )

  it('names its verdicts, the day shown, the chart and the days outside', async () => {
    const user = userEvent.setup()
    const section = await open()

    const verdicts = await section.findByRole('group', { name: said.verdicts })
    expect(section.getByText(said.lede)).toBeInTheDocument()
    for (const [name, verdict] of [said.fitness, said.fatigue]) {
      expect(
        within(verdicts).getByText(name).nextElementSibling?.textContent,
      ).toBe(verdict)
    }
    for (const note of said.notes) {
      expect(section.getByText(note)).toBeInTheDocument()
    }

    const sides = section.getByRole('table', { name: said.dayShown })
    expect(heads(sides)).toEqual(said.sides)
    expect(cells(sides)).toEqual(said.side)
    const chart = section.getByRole('slider', { name: said.chart })
    expect(chart).toHaveAttribute('aria-valuetext', said.spoken)
    expect(new Set(lines(chart))).toEqual(
      new Set([said.fitness[0], said.fatigue[0]]),
    )
    expect(lines(chart)).toHaveLength(2)
    chart.focus()
    await user.keyboard('{Home}')
    await user.click(section.getByRole('button', { name: said.back }))
    expect(chart).toHaveAttribute('aria-valuetext', said.spoken)

    const outside = section.getByRole('table', { name: said.outside })
    expect(heads(outside)).toEqual(said.heads)
    expect(cells(outside)).toEqual(said.row)
  })

  it('says so when no day can be compared yet', async () => {
    const section = await open(withDaily({ days: [] }))

    expect(await section.findByText(said.noneYet)).toBeInTheDocument()
  })

  it('says one day and one activity as one, and that no day is outside', async () => {
    const section = await open({
      ...withDaily({
        warm_up_days: 1,
        fitness: { compared: 1, agreeing: 1, met: true },
        days: dataCheckExample.daily.days.filter(
          (day) => day.fitness_agrees && day.fatigue_agrees,
        ),
      }),
      load_sources: { ours: 1, total: 1 },
    })

    expect(await section.findByText(said.noneOutside)).toBeInTheDocument()
    for (const sentence of said.one) {
      expect(section.getByText(sentence)).toBeInTheDocument()
    }
    const verdicts = section.getByRole('group', { name: said.verdicts })
    expect(
      within(verdicts).getByText(said.fitness[0]).nextElementSibling
        ?.textContent,
    ).toBe(said.oneDay)
  })

  it('says one activity as one when it does not bring a load of ours', () => {
    speaking(said.language)

    expect(wordsNow(dailyCheckWords).sources(0, 1)).toContain(said.noneOfOne)
  })
})
