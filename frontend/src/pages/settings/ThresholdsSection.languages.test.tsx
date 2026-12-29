import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type {
  IntervalsThresholds,
  PracticedSport,
  Thresholds,
  ThresholdsConfirmed,
  ThresholdSource,
} from '../../api/types'
import { stubBackend } from '../../test/backend'
import {
  cssFromTestExample,
  intervalsThresholdsExample,
  profileExample,
  thresholdsExample,
} from '../../test/examples'
import { speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'
import { wordsNow } from '../../words/catalog'
import { countedFor, loadsWorkedOutWords } from './thresholdsSectionWords'
import { thresholdKey } from './thresholdWords'

/**
 * The Thresholds section of Settings in Portuguese and Spanish: what holds, a
 * new value for each of the nine, the CSS from test times and what
 * Intervals.icu holds. Every value is the examples' or made up. What the
 * rides, the runs and the swims show has tests of its own, and so has a pace
 * typed and sent (`typedPace.languages.test.tsx`).
 */

const SAID = [
  {
    language: 'pt',
    title: 'Limiares',
    ledes: [
      'Seus limiares, para cada esporte que você pratica. O FTP da bike é o do rolo: a potência só é prescrita ali. Um valor só muda quando você confirma um aqui.',
      'A carga de um pedal é calculada com o FTP em vigor no dia dele, a de uma corrida com o ritmo de limiar e a de um treino de natação com o CSS; nos dias anteriores ao seu primeiro limiar, com o que o Intervals.icu registrou. A carga de uma corrida ou de um treino de natação só conta para seu condicionamento a partir do primeiro dia do seu próprio limiar: antes dele, conta a carga do próprio Intervals.icu. O plano gerado em Planejamento lê o FTP e o LTHR da bike, o ritmo de limiar da corrida e o CSS da natação, para os esportes que ele planeja. Uma carga por frequência cardíaca lê o LTHR e a frequência cardíaca máxima do esporte dela, os da bike para um pedal sem potência medida e para qualquer outra atividade, e só conta quando você tem os dois em vigor.',
    ],
    importFirst:
      'Importe primeiro o histórico, na seção Intervals.icu, acima: não há limiar sem atleta, e não há atleta antes de chegar algum dado.',
    sports: ['Bike', 'Corrida', 'Natação'],
    elsewhere: {
      both: 'Os limiares da corrida e da natação aparecem aqui quando você marcar Corrida ou Natação em Perfil, acima.',
      run: 'Os limiares da corrida aparecem aqui quando você marcar Corrida em Perfil, acima.',
      swim: 'Os limiares da natação aparecem aqui quando você marcar Natação em Perfil, acima.',
    },
    ftp: '250 W desde 10 de nov. de 2026, valor do Intervals.icu',
    ftpByHand: '250 W desde 10 de nov. de 2026, valor digitado à mão',
    ftpEstimated: '250 W desde 10 de nov. de 2026, valor da nossa estimativa',
    notSet: 'Sem valor definido',
    proposed: 'Proposto: 262 W. Veja o que os pedais mostram.',
    ridesShow: 'o que os pedais mostram',
    before: 'O que estava em vigor antes',
    held: '240 W a partir de 1 de set. de 2026, valor digitado à mão',
    holdsFrom: 'Em vigor a partir de',
    confirm: 'Confirmar',
    cancel: 'Cancelar',
    confirmed: 'Confirmado.',
    zwift:
      'O Zwift e o Intervals.icu guardam cada um o próprio FTP, e este aplicativo não altera nenhum dos dois: defina o mesmo valor lá.',
    nine: {
      bike_ftp: {
        button: 'Alterar o FTP da bike',
        form: 'FTP, novo valor',
        field: 'FTP, em watts',
        hint: 'Um número inteiro de 50 a 600.',
        day: 'A carga de todos os pedais a partir deste dia é recalculada com este FTP.',
      },
      bike_lthr: {
        button: 'Alterar o LTHR da bike',
        form: 'LTHR, novo valor',
        field: 'LTHR, em batimentos por minuto',
        hint: 'Um número inteiro de 80 a 220.',
        day: 'A carga por frequência cardíaca de todos os pedais sem potência medida e de todas as atividades de outros esportes a partir deste dia é recalculada com este LTHR.',
      },
      bike_max_hr: {
        button: 'Definir a frequência cardíaca máxima da bike',
        form: 'Frequência cardíaca máxima, novo valor',
        field: 'Frequência cardíaca máxima, em batimentos por minuto',
        hint: 'Um número inteiro de 100 a 240.',
        day: 'A carga por frequência cardíaca de todos os pedais sem potência medida e de todas as atividades de outros esportes a partir deste dia é recalculada com esta frequência cardíaca máxima.',
      },
      run_threshold_pace: {
        button: 'Alterar o ritmo de limiar da corrida',
        form: 'Ritmo de limiar, novo valor',
        field: 'Ritmo de limiar, por quilômetro',
        hint: 'Minutos e dois dígitos de segundos, como 4:05, de 2:30 a 10:00.',
        day: 'A carga de todas as corridas a partir deste dia é recalculada com este ritmo de limiar.',
      },
      run_lthr: {
        button: 'Alterar o LTHR da corrida',
        form: 'LTHR, novo valor',
        field: 'LTHR, em batimentos por minuto',
        hint: 'Um número inteiro de 80 a 220.',
        day: 'A carga por frequência cardíaca de todas as corridas a partir deste dia é recalculada com este LTHR.',
      },
      run_max_hr: {
        button: 'Definir a frequência cardíaca máxima da corrida',
        form: 'Frequência cardíaca máxima, novo valor',
        field: 'Frequência cardíaca máxima, em batimentos por minuto',
        hint: 'Um número inteiro de 100 a 240.',
        day: 'A carga por frequência cardíaca de todas as corridas a partir deste dia é recalculada com esta frequência cardíaca máxima.',
      },
      swim_css: {
        button: 'Alterar o CSS da natação',
        form: 'CSS, novo valor',
        field: 'CSS, por 100 m',
        hint: 'Minutos e dois dígitos de segundos, como 1:40, ou com meio segundo, como 1:40,5, de 0:50 a 5:00.',
        day: 'A carga de todos os treinos de natação a partir deste dia é recalculada com este CSS.',
      },
      swim_lthr: {
        button: 'Alterar o LTHR da natação',
        form: 'LTHR, novo valor',
        field: 'LTHR, em batimentos por minuto',
        hint: 'Um número inteiro de 80 a 220.',
        day: 'A carga por frequência cardíaca de todos os treinos de natação a partir deste dia é recalculada com este LTHR.',
      },
      swim_max_hr: {
        button: 'Definir a frequência cardíaca máxima da natação',
        form: 'Frequência cardíaca máxima, novo valor',
        field: 'Frequência cardíaca máxima, em batimentos por minuto',
        hint: 'Um número inteiro de 100 a 240.',
        day: 'A carga por frequência cardíaca de todos os treinos de natação a partir deste dia é recalculada com esta frequência cardíaca máxima.',
      },
    },
    loads: {
      ride: [
        'Nenhum pedal teve a carga alterada.',
        'A carga de 1 pedal foi recalculada.',
        'A carga de 12 pedais foi recalculada.',
      ],
      run: [
        'Nenhuma corrida teve a carga alterada.',
        'A carga de 1 corrida foi recalculada.',
        'A carga de 12 corridas foi recalculada.',
      ],
      swim: [
        'Nenhum treino de natação teve a carga alterada.',
        'A carga de 1 treino de natação foi recalculada.',
        'A carga de 12 treinos de natação foi recalculada.',
      ],
      activity: [
        'Nenhuma atividade teve a carga alterada.',
        'A carga de 1 atividade foi recalculada.',
        'A carga de 12 atividades foi recalculada.',
      ],
    },
    test: {
      legend: 'Ou calcule a partir de tempos de teste',
      explained:
        'Um teste de 400 m e um de 200 m, os dois na intensidade máxima, cronometrados no mesmo dia.',
      long: 'Tempo dos 400 m',
      short: 'Tempo dos 200 m',
      workOut: 'Calcular o CSS',
    },
    atIntervals: {
      heading: 'O que o Intervals.icu tem',
      see: 'Veja o que o Intervals.icu tem agora para estes limiares. Nada é adotado até você confirmar.',
      lookUp: 'Consultar no Intervals.icu',
      none: 'O Intervals.icu não tem nenhum destes limiares.',
      trainer: '245 W, o FTP do Intervals.icu para o rolo',
      kinds: {
        Bike: ['FTP', 'LTHR', 'Frequência cardíaca máxima'],
        Corrida: ['Ritmo de limiar', 'LTHR', 'Frequência cardíaca máxima'],
        Natação: ['CSS', 'LTHR', 'Frequência cardíaca máxima'],
      },
      use: 'Usar este valor como o ritmo de limiar da corrida',
    },
  },
  {
    language: 'es',
    title: 'Umbrales',
    ledes: [
      'Tus umbrales, para cada deporte que practicas. El FTP de la bici es el del rodillo: la potencia solo se prescribe ahí. Un valor solo cambia cuando confirmas uno aquí.',
      'La carga de una salida en bici se calcula con el FTP vigente ese día, la de una sesión de carrera con el ritmo umbral y la de una sesión de natación con el CSS; en los días anteriores a tu primer umbral, con el que registró Intervals.icu. La carga de una sesión de carrera o de natación solo cuenta para tu condición física a partir del primer día de tu propio umbral: antes de él, cuenta la carga del propio Intervals.icu. El plan generado en Planificación lee el FTP y el LTHR de la bici, el ritmo umbral de la carrera a pie y el CSS de la natación, para los deportes que planifica. Una carga por frecuencia cardíaca lee el LTHR y la frecuencia cardíaca máxima de su deporte, los de la bici para una salida en bici sin potencia medida y para cualquier otra actividad, y solo cuenta cuando tus dos valores están vigentes.',
    ],
    importFirst:
      'Importa primero el historial, en la sección Intervals.icu, más arriba: no hay umbral sin atleta, y no hay atleta antes de que llegue algún dato.',
    sports: ['Bici', 'Carrera', 'Natación'],
    elsewhere: {
      both: 'Los umbrales de la carrera a pie y de la natación aparecerán aquí cuando marques Carrera o Natación en Perfil, más arriba.',
      run: 'Los umbrales de la carrera a pie aparecerán aquí cuando marques Carrera en Perfil, más arriba.',
      swim: 'Los umbrales de la natación aparecerán aquí cuando marques Natación en Perfil, más arriba.',
    },
    ftp: '250 W desde el 10 nov 2026, valor de Intervals.icu',
    ftpByHand: '250 W desde el 10 nov 2026, valor introducido a mano',
    ftpEstimated: '250 W desde el 10 nov 2026, valor de nuestra estimación',
    notSet: 'Sin valor definido',
    proposed: 'Propuesto: 262 W. Mira lo que muestran las sesiones en bici.',
    ridesShow: 'lo que muestran las sesiones en bici',
    before: 'Lo que estaba vigente antes',
    held: '240 W a partir del 1 sept 2026, valor introducido a mano',
    holdsFrom: 'Vigente a partir de',
    confirm: 'Confirmar',
    cancel: 'Cancelar',
    confirmed: 'Confirmado.',
    zwift:
      'Zwift e Intervals.icu guardan cada uno su propio FTP, y esta aplicación no modifica ninguno de los dos: define allí el mismo valor.',
    nine: {
      bike_ftp: {
        button: 'Modificar el FTP de la bici',
        form: 'FTP, nuevo valor',
        field: 'FTP, en vatios',
        hint: 'Un número entero de 50 a 600.',
        day: 'La carga de todas las salidas en bici a partir de este día se vuelve a calcular con este FTP.',
      },
      bike_lthr: {
        button: 'Modificar el LTHR de la bici',
        form: 'LTHR, nuevo valor',
        field: 'LTHR, en latidos por minuto',
        hint: 'Un número entero de 80 a 220.',
        day: 'La carga por frecuencia cardíaca de todas las salidas en bici sin potencia medida y de todas las actividades de otros deportes a partir de este día se vuelve a calcular con este LTHR.',
      },
      bike_max_hr: {
        button: 'Definir la frecuencia cardíaca máxima de la bici',
        form: 'Frecuencia cardíaca máxima, nuevo valor',
        field: 'Frecuencia cardíaca máxima, en latidos por minuto',
        hint: 'Un número entero de 100 a 240.',
        day: 'La carga por frecuencia cardíaca de todas las salidas en bici sin potencia medida y de todas las actividades de otros deportes a partir de este día se vuelve a calcular con esta frecuencia cardíaca máxima.',
      },
      run_threshold_pace: {
        button: 'Modificar el ritmo umbral de la carrera a pie',
        form: 'Ritmo umbral, nuevo valor',
        field: 'Ritmo umbral, por kilómetro',
        hint: 'Minutos y dos dígitos de segundos, como 4:05, de 2:30 a 10:00.',
        day: 'La carga de todas las sesiones de carrera a partir de este día se vuelve a calcular con este ritmo umbral.',
      },
      run_lthr: {
        button: 'Modificar el LTHR de la carrera a pie',
        form: 'LTHR, nuevo valor',
        field: 'LTHR, en latidos por minuto',
        hint: 'Un número entero de 80 a 220.',
        day: 'La carga por frecuencia cardíaca de todas las sesiones de carrera a partir de este día se vuelve a calcular con este LTHR.',
      },
      run_max_hr: {
        button: 'Definir la frecuencia cardíaca máxima de la carrera a pie',
        form: 'Frecuencia cardíaca máxima, nuevo valor',
        field: 'Frecuencia cardíaca máxima, en latidos por minuto',
        hint: 'Un número entero de 100 a 240.',
        day: 'La carga por frecuencia cardíaca de todas las sesiones de carrera a partir de este día se vuelve a calcular con esta frecuencia cardíaca máxima.',
      },
      swim_css: {
        button: 'Modificar el CSS de la natación',
        form: 'CSS, nuevo valor',
        field: 'CSS, por 100 m',
        hint: 'Minutos y dos dígitos de segundos, como 1:40, o con medio segundo, como 1:40,5, de 0:50 a 5:00.',
        day: 'La carga de todas las sesiones de natación a partir de este día se vuelve a calcular con este CSS.',
      },
      swim_lthr: {
        button: 'Modificar el LTHR de la natación',
        form: 'LTHR, nuevo valor',
        field: 'LTHR, en latidos por minuto',
        hint: 'Un número entero de 80 a 220.',
        day: 'La carga por frecuencia cardíaca de todas las sesiones de natación a partir de este día se vuelve a calcular con este LTHR.',
      },
      swim_max_hr: {
        button: 'Definir la frecuencia cardíaca máxima de la natación',
        form: 'Frecuencia cardíaca máxima, nuevo valor',
        field: 'Frecuencia cardíaca máxima, en latidos por minuto',
        hint: 'Un número entero de 100 a 240.',
        day: 'La carga por frecuencia cardíaca de todas las sesiones de natación a partir de este día se vuelve a calcular con esta frecuencia cardíaca máxima.',
      },
    },
    loads: {
      ride: [
        'No cambió la carga de ninguna salida en bici.',
        'Se volvió a calcular la carga de 1 salida en bici.',
        'Se volvió a calcular la carga de 12 salidas en bici.',
      ],
      run: [
        'No cambió la carga de ninguna sesión de carrera.',
        'Se volvió a calcular la carga de 1 sesión de carrera.',
        'Se volvió a calcular la carga de 12 sesiones de carrera.',
      ],
      swim: [
        'No cambió la carga de ninguna sesión de natación.',
        'Se volvió a calcular la carga de 1 sesión de natación.',
        'Se volvió a calcular la carga de 12 sesiones de natación.',
      ],
      activity: [
        'No cambió la carga de ninguna actividad.',
        'Se volvió a calcular la carga de 1 actividad.',
        'Se volvió a calcular la carga de 12 actividades.',
      ],
    },
    test: {
      legend: 'O calcúlalo a partir de tiempos de test',
      explained:
        'Un test de 400 m y uno de 200 m, los dos a la máxima intensidad, cronometrados el mismo día.',
      long: 'Tiempo de los 400 m',
      short: 'Tiempo de los 200 m',
      workOut: 'Calcular el CSS',
    },
    atIntervals: {
      heading: 'Lo que tiene Intervals.icu',
      see: 'Mira lo que Intervals.icu tiene ahora para estos umbrales. No se adopta nada hasta que lo confirmes.',
      lookUp: 'Consultar en Intervals.icu',
      none: 'Intervals.icu no tiene ninguno de estos umbrales.',
      trainer: '245 W, el FTP de Intervals.icu para el rodillo',
      kinds: {
        Bici: ['FTP', 'LTHR', 'Frecuencia cardíaca máxima'],
        Carrera: ['Ritmo umbral', 'LTHR', 'Frecuencia cardíaca máxima'],
        Natación: ['CSS', 'LTHR', 'Frecuencia cardíaca máxima'],
      },
      use: 'Usar este valor como el ritmo umbral de la carrera a pie',
    },
  },
] as const

const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const CONFIRM = 'POST /api/v1/athlete/thresholds'
const AT_INTERVALS = 'GET /api/v1/athlete/thresholds/intervals'
const CSS_FROM_TEST = 'POST /api/v1/athlete/thresholds/css-from-test'

const json = (body: unknown) => () => Response.json(body)

type Routes = Parameters<typeof stubBackend>[0]

/** The example, its FTP in force come from `source`. */
const ftpFrom = (source: ThresholdSource): Thresholds => ({
  ...thresholdsExample,
  thresholds: thresholdsExample.thresholds.map((one) =>
    one.kind === 'ftp'
      ? { ...one, in_force: { ...one.in_force!, source } }
      : one,
  ),
})

const loadsChanged = (count: number) =>
  json({
    ...thresholdsExample,
    loads_changed: count,
  } satisfies ThresholdsConfirmed)

describe.each(SAID)('the Thresholds section in $language', (said) => {
  async function open(
    routes: Routes = {},
    sports: PracticedSport[] = ['bike', 'run', 'swim'],
  ) {
    speaking(said.language)
    stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/athlete': json({ ...profileExample, sports }),
      ...routes,
    })
    renderApp('/settings')
    const region = await screen.findByRole('region', { name: said.title })
    return { section: within(region), user: userEvent.setup() }
  }

  it('says what the thresholds are and what holds, under each sport', async () => {
    const { section } = await open()

    for (const sport of said.sports) {
      expect(
        await section.findByRole('heading', { level: 3, name: sport }),
      ).toBeInTheDocument()
    }
    for (const lede of said.ledes) {
      expect(section.getByText(lede)).toBeInTheDocument()
    }
    const ftp = section.getByRole('group', { name: 'FTP' })
    expect(ftp).toHaveTextContent(said.ftp)
    expect(within(ftp).getByText(said.before)).toBeInTheDocument()
    expect(within(ftp).getByText(said.held)).toBeInTheDocument()
    expect(section.getAllByText(said.notSet)).toHaveLength(3)
    const link = await within(ftp).findByRole('link', { name: said.ridesShow })
    expect(link.parentElement).toHaveTextContent(said.proposed)
    for (const { button } of Object.values(said.nine)) {
      expect(section.getByRole('button', { name: button })).toBeInTheDocument()
    }
  })

  it.each([
    { source: 'manual', text: said.ftpByHand },
    { source: 'estimated', text: said.ftpEstimated },
  ] as const)('says of a value that is $source', async ({ source, text }) => {
    const { section } = await open({ [THRESHOLDS]: json(ftpFrom(source)) })

    expect(
      await section.findByRole('group', { name: 'FTP' }),
    ).toHaveTextContent(text)
  })

  it('says to import the history first', async () => {
    const { section } = await open({
      [THRESHOLDS]: json({ today: null, thresholds: [] } satisfies Thresholds),
    })

    expect(await section.findByText(said.importFirst)).toBeInTheDocument()
  })

  it.each([
    { sports: ['bike'], text: said.elsewhere.both },
    { sports: ['bike', 'swim'], text: said.elsewhere.run },
    { sports: ['bike', 'run'], text: said.elsewhere.swim },
  ] as { sports: PracticedSport[]; text: string }[])(
    'says where the others are to an athlete of $sports',
    async ({ sports, text }) => {
      const { section } = await open({}, sports)

      expect(await section.findByText(text)).toBeInTheDocument()
    },
  )

  it('asks for a new value of each of the nine in its own words', async () => {
    const { section, user } = await open()
    await section.findByRole('button', { name: said.nine.swim_css.button })

    for (const one of thresholdsExample.thresholds) {
      const words = said.nine[thresholdKey(one)]
      await user.click(section.getByRole('button', { name: words.button }))
      const form = within(section.getByRole('form', { name: words.form }))
      expect(form.getByLabelText(words.field)).toHaveAccessibleDescription(
        words.hint,
      )
      expect(form.getByLabelText(said.holdsFrom)).toHaveAccessibleDescription(
        words.day,
      )
      await user.click(form.getByRole('button', { name: said.cancel }))
      expect(section.queryByRole('form')).toBeNull()
    }
  })

  it('says what a confirmed FTP changed, and to set it in Zwift too', async () => {
    const { section, user } = await open({ [CONFIRM]: loadsChanged(12) })
    await user.click(
      await section.findByRole('button', { name: said.nine.bike_ftp.button }),
    )
    await user.click(section.getByRole('button', { name: said.confirm }))

    expect(await section.findByRole('status')).toHaveTextContent(
      `${said.confirmed} ${said.loads.ride[2]}`,
    )
    expect(section.getByText(said.zwift)).toBeInTheDocument()
  })

  it('counts what a confirmation changed, none, one and many, by its threshold', () => {
    speaking(said.language)
    const words = wordsNow(loadsWorkedOutWords)

    expect(thresholdsExample.thresholds.map(countedFor)).toEqual([
      ...['ride', 'activity', 'activity'],
      ...['run', 'run', 'run'],
      ...['swim', 'swim', 'swim'],
    ])
    for (const what of ['ride', 'run', 'swim', 'activity'] as const) {
      expect([0, 1, 12].map((count) => words[what](count))).toEqual(
        said.loads[what],
      )
    }
  })

  it('works a CSS out from test times', async () => {
    const { section, user } = await open({
      [CSS_FROM_TEST]: json(cssFromTestExample),
    })
    await user.click(
      await section.findByRole('button', { name: said.nine.swim_css.button }),
    )
    const test = section.getByRole('group', { name: said.test.legend })
    expect(test).toHaveAccessibleDescription(said.test.explained)
    await user.type(within(test).getByLabelText(said.test.long), '6:40')
    await user.type(within(test).getByLabelText(said.test.short), '3:10')
    await user.click(
      within(test).getByRole('button', { name: said.test.workOut }),
    )

    const field = section.getByLabelText(said.nine.swim_css.field)
    await vi.waitFor(() => expect(field).toHaveFocus())
    expect(field).toHaveValue('1:38,5')
  })

  it('lists what Intervals.icu holds, and takes one of them into its form', async () => {
    const { section, user } = await open({
      [AT_INTERVALS]: json(intervalsThresholdsExample),
    })
    const held = within(
      await section.findByRole('group', { name: said.atIntervals.heading }),
    )
    expect(held.getByText(said.atIntervals.see)).toBeInTheDocument()
    await user.click(
      held.getByRole('button', { name: said.atIntervals.lookUp }),
    )

    expect(await held.findByText(said.atIntervals.trainer)).toBeInTheDocument()
    for (const [sport, kinds] of Object.entries(said.atIntervals.kinds)) {
      const rows = within(held.getByRole('list', { name: sport })).getAllByRole(
        'listitem',
      )
      expect(rows.map((row) => row.firstChild?.textContent)).toEqual(kinds)
    }
    await user.click(held.getByRole('button', { name: said.atIntervals.use }))
    expect(
      section.getByLabelText(said.nine.run_threshold_pace.field),
    ).toHaveValue('4:08')
  })

  it('says when Intervals.icu holds none of them', async () => {
    const { section, user } = await open({
      [AT_INTERVALS]: json({
        indoor_ftp: false,
        thresholds: [],
      } satisfies IntervalsThresholds),
    })
    await user.click(
      await section.findByRole('button', { name: said.atIntervals.lookUp }),
    )

    expect(await section.findByText(said.atIntervals.none)).toBeInTheDocument()
  })
})
