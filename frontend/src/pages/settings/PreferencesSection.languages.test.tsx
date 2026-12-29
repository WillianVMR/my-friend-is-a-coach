import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import serverWords from '../../../mock/words.json'
import type { Preferences } from '../../api/preferences'
import type { PracticedSport } from '../../api/types'
import { stubBackend } from '../../test/backend'
import { preferencesExample, profileExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { figures } from '../../test/read'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'
import type { Language } from '../../words/language'

/**
 * The preferences in Portuguese and Spanish: as they stand, in each state of
 * their parts, and the form they are changed in. Every choice is made up. The
 * English is held by the tests of the screen, and what the section opens with
 * by `preferencesLede.test.tsx`.
 */

const REFUSED = 'The long ride and the rest day cannot be the same day'

/** A sentence of the server's as it sends it in `language`. */
const inWords = (english: string, language: Language) =>
  serverWords.find((one) => one.en === english)![language]

const ALL: PracticedSport[] = ['bike', 'run', 'swim']

const SAID = [
  {
    language: 'pt',
    section: 'Preferências',
    ledes: [
      [
        ['bike'],
        false,
        'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso e onde os pedais leves são feitos.',
      ],
      [
        ['run'],
        false,
        'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos e o dia da corrida longa.',
      ],
      [
        ['bike', 'swim'],
        false,
        'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos, os dias dos bricks e sua própria divisão por esporte.',
      ],
      [
        ['bike', 'run'],
        false,
        'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos, o dia da corrida longa, os dias dos bricks e sua própria divisão por esporte.',
      ],
      [
        ['bike'],
        true,
        'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos e seus dias de limiar duplo.',
      ],
      [
        ['run'],
        true,
        'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos, o dia da corrida longa e seus dias de limiar duplo.',
      ],
      [
        ['bike', 'swim'],
        true,
        'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos, os dias dos bricks, sua própria divisão por esporte e seus dias de limiar duplo.',
      ],
      [
        ['bike', 'run'],
        true,
        'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos, o dia da corrida longa, os dias dos bricks, sua própria divisão por esporte e seus dias de limiar duplo.',
      ],
    ],
    whatReadsThem: 'O plano gerado em Planejamento lê as preferências.',
    importFirst:
      'Importe primeiro o histórico, na seção Intervals.icu, acima: não há preferências sem atleta, e não há atleta antes de chegar algum dado.',
    yours: 'Suas preferências',
    stored: {
      'Pedal longo': 'Sábado',
      'Dia de descanso': 'Segunda-feira',
      'Corrida longa': 'Quinta-feira',
      'Pedais leves': 'No rolo',
    },
    without: {
      'Pedal longo': 'Sem preferência',
      'Dia de descanso': 'Sem preferência',
      'Corrida longa': 'Sem preferência',
      'Pedais leves': 'Ao ar livre',
    },
    yourBricks: 'Seus bricks',
    storedBricks: { Sábado: 'Bike e depois corrida' },
    ownSplit: 'Sua própria divisão por esporte',
    shares: { Bike: '45%', Corrida: '35%', Natação: '20%' },
    lines: [
      'O dia de descanso é um desejo: o plano o respeita quando a semana permite. Não é uma regra.',
      'As semanas com treinos de corrida reservam este dia para a corrida longa.',
      'Um brick são dois ou três treinos, um logo depois do outro, em uma mesma janela, na ordem da prova.',
      'Um dia de brick é um dia em que um brick pode entrar. Sem orientações, os bricks entram em semanas alternadas; as orientações de uma semana, em Planejamento, podem definir outra coisa.',
      'O percentual de cada esporte no tempo planejado de uma semana. As orientações de uma semana, em Planejamento, podem definir outra divisão para essa semana.',
      'Um dia de limiar duplo tem dois treinos de limiar, cada um na sua própria janela do dia, e o plano inclui um desses dias quando a semana tem espaço.',
      'Seus dias de limiar duplo: terça-feira e sexta-feira.',
    ],
    threeDays: 'Seus dias de limiar duplo: terça-feira, quinta-feira e sábado.',
    oneDay: 'Seus dias de limiar duplo: domingo.',
    nothing: [
      'Nenhum dia tem brick.',
      'Você não tem sua própria divisão por esporte: o plano divide cada semana pelos percentuais padrão.',
      'Nenhum dia é de limiar duplo.',
    ],
    notRead:
      'Sua divisão por esporte inclui esportes diferentes dos do seu perfil, por isso o plano não a lê.',
    kept: 'Sua divisão por esporte inclui esportes diferentes dos do seu perfil, por isso o plano não a lê. Ela continua como está, a menos que você altere esta parte.',
    splitOff:
      'Sem uma divisão própria, o plano divide cada semana pelos percentuais padrão.',
    change: 'Alterar as preferências',
    longRide: 'Pedal longo',
    days: [
      'Segunda-feira',
      'Terça-feira',
      'Quarta-feira',
      'Quinta-feira',
      'Sexta-feira',
      'Sábado',
      'Domingo',
    ],
    noPreference: 'Sem preferência',
    aWish:
      'Um desejo: o plano o respeita quando a semana permite. Não é uma regra.',
    restDay: 'Dia de descanso',
    legends: [
      'Bricks',
      'Sua própria divisão por esporte',
      'Dias de limiar duplo',
      'Pedais leves',
    ],
    brickHints: [
      'Um brick são dois ou três treinos, um logo depois do outro, em uma mesma janela, na ordem da prova.',
      'Um dia de brick é um dia em que um brick pode entrar. Sem orientações, os bricks entram em semanas alternadas; as orientações de uma semana, em Planejamento, podem definir outra coisa.',
      'O dia de um brick tem só o brick.',
      'Um brick é planejado quando uma mesma janela do dia dele permite todos os esportes do brick e tem espaço para eles. Caso contrário, ele fica de fora, e a semana avisa.',
    ],
    kinds: [
      'Nenhum',
      'Bike e depois corrida',
      'Natação e depois bike',
      'Natação e depois corrida',
      'Natação, bike e depois corrida',
    ],
    setOwnSplit: 'Definir sua própria divisão por esporte',
    splitHint:
      'Os percentuais variam de 5% em 5%, são de no mínimo 10% e somam 100%.',
    shareFields: ['Bike, em %', 'Corrida, em %', 'Natação, em %'],
    places: ['No rolo', 'Ao ar livre'],
    save: 'Salvar',
    cancel: 'Cancelar',
    saved: 'Salvo.',
  },
  {
    language: 'es',
    section: 'Preferencias',
    ledes: [
      [
        ['bike'],
        false,
        'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso y dónde se hacen las sesiones suaves en bici.',
      ],
      [
        ['run'],
        false,
        'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici y el día del rodaje largo.',
      ],
      [
        ['bike', 'swim'],
        false,
        'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici, los días de los bricks y tu propio reparto por deporte.',
      ],
      [
        ['bike', 'run'],
        false,
        'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici, el día del rodaje largo, los días de los bricks y tu propio reparto por deporte.',
      ],
      [
        ['bike'],
        true,
        'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici y tus días de doble umbral.',
      ],
      [
        ['run'],
        true,
        'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici, el día del rodaje largo y tus días de doble umbral.',
      ],
      [
        ['bike', 'swim'],
        true,
        'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici, los días de los bricks, tu propio reparto por deporte y tus días de doble umbral.',
      ],
      [
        ['bike', 'run'],
        true,
        'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici, el día del rodaje largo, los días de los bricks, tu propio reparto por deporte y tus días de doble umbral.',
      ],
    ],
    whatReadsThem: 'El plan generado en Planificación lee las preferencias.',
    importFirst:
      'Importa primero el historial, en la sección Intervals.icu, más arriba: no hay preferencias sin atleta, y no hay atleta antes de que llegue algún dato.',
    yours: 'Tus preferencias',
    stored: {
      'Salida larga': 'Sábado',
      'Día de descanso': 'Lunes',
      'Rodaje largo': 'Jueves',
      'Sesiones suaves en bici': 'En rodillo',
    },
    without: {
      'Salida larga': 'Sin preferencia',
      'Día de descanso': 'Sin preferencia',
      'Rodaje largo': 'Sin preferencia',
      'Sesiones suaves en bici': 'Al aire libre',
    },
    yourBricks: 'Tus bricks',
    storedBricks: { Sábado: 'Bici y luego carrera' },
    ownSplit: 'Tu propio reparto por deporte',
    // Spanish puts a space that does not break before the sign.
    shares: {
      Bici: '45\u00a0%',
      Carrera: '35\u00a0%',
      Natación: '20\u00a0%',
    },
    lines: [
      'El día de descanso es un deseo: el plan lo respeta cuando la semana lo permite. No es una regla.',
      'Las semanas con sesiones de carrera reservan este día para el rodaje largo.',
      'Un brick son dos o tres sesiones, una justo después de la otra, en una misma franja, en el orden de la prueba.',
      'Un día de brick es un día en el que puede ir un brick. Sin indicaciones, los bricks van en semanas alternas; las indicaciones de una semana, en Planificación, pueden definir otra cosa.',
      'El porcentaje de cada deporte en el tiempo planificado de una semana. Las indicaciones de una semana, en Planificación, pueden definir otro reparto para esa semana.',
      'Un día de doble umbral tiene dos sesiones de umbral, cada una en su propia franja del día, y el plan incluye uno de esos días cuando la semana tiene espacio.',
      'Tus días de doble umbral: martes y viernes.',
    ],
    threeDays: 'Tus días de doble umbral: martes, jueves y sábado.',
    oneDay: 'Tus días de doble umbral: domingo.',
    nothing: [
      'Ningún día tiene brick.',
      'No tienes tu propio reparto por deporte: el plan reparte cada semana según sus porcentajes predeterminados.',
      'Ningún día es de doble umbral.',
    ],
    notRead:
      'Tu reparto por deporte incluye deportes distintos de los de tu perfil, por eso el plan no lo lee.',
    kept: 'Tu reparto por deporte incluye deportes distintos de los de tu perfil, por eso el plan no lo lee. Se queda como está, salvo que modifiques esta parte.',
    splitOff:
      'Sin un reparto propio, el plan reparte cada semana según sus porcentajes predeterminados.',
    change: 'Modificar las preferencias',
    longRide: 'Salida larga',
    days: [
      'Lunes',
      'Martes',
      'Miércoles',
      'Jueves',
      'Viernes',
      'Sábado',
      'Domingo',
    ],
    noPreference: 'Sin preferencia',
    aWish:
      'Un deseo: el plan lo respeta cuando la semana lo permite. No es una regla.',
    restDay: 'Día de descanso',
    legends: [
      'Bricks',
      'Tu propio reparto por deporte',
      'Días de doble umbral',
      'Sesiones suaves en bici',
    ],
    brickHints: [
      'Un brick son dos o tres sesiones, una justo después de la otra, en una misma franja, en el orden de la prueba.',
      'Un día de brick es un día en el que puede ir un brick. Sin indicaciones, los bricks van en semanas alternas; las indicaciones de una semana, en Planificación, pueden definir otra cosa.',
      'El día de un brick tiene solo el brick.',
      'Un brick se planifica cuando una misma franja de su día permite todos sus deportes y tiene espacio para ellos. Si no, queda fuera, y la semana lo indica.',
    ],
    kinds: [
      'Ninguno',
      'Bici y luego carrera',
      'Natación y luego bici',
      'Natación y luego carrera',
      'Natación, bici y luego carrera',
    ],
    setOwnSplit: 'Definir tu propio reparto por deporte',
    splitHint:
      'Cada porcentaje va de 5\u00a0% en 5\u00a0%, es del 10\u00a0% como mínimo, y todos suman el 100\u00a0%.',
    shareFields: ['Bici, en %', 'Carrera, en %', 'Natación, en %'],
    places: ['En rodillo', 'Al aire libre'],
    save: 'Guardar',
    cancel: 'Cancelar',
    saved: 'Guardado.',
  },
] as const

describe.each(SAID)('the preferences in $language', (said) => {
  /** The section with these preferences, and `after` as the answer to a save. */
  async function open(
    changes: Partial<Preferences> = {},
    sports: readonly PracticedSport[] = ALL,
    after: () => Response = () => Response.json(preferencesExample),
  ) {
    speaking(said.language)
    stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/athlete': () => Response.json({ ...profileExample, sports }),
      'GET /api/v1/preferences': () =>
        Response.json({ ...preferencesExample, ...changes }),
      'PUT /api/v1/preferences': after,
    })
    renderApp('/settings')
    const section = await screen.findByRole('region', { name: said.section })
    return { section, user: userEvent.setup() }
  }

  /** The same for the three sports, with the form open. */
  async function openForm(
    changes: Partial<Preferences> = {},
    after?: () => Response,
  ) {
    const { section, user } = await open(changes, ALL, after)
    await user.click(
      await within(section).findByRole('button', { name: said.change }),
    )
    const element = within(section).getByRole('form', { name: said.change })
    return { section, user, element, form: within(element) }
  }

  const texts = (inside: Element, selector: string) =>
    Array.from(inside.querySelectorAll(selector), (one) => one.textContent)

  it.each(
    said.ledes.map(([sports, doubles, lede]) => ({ sports, doubles, lede })),
  )(
    'opens for $sports, double threshold days offered: $doubles',
    async ({ sports, doubles, lede }) => {
      const { section } = await open({ doubles_offered: doubles }, sports)
      await waitFor(() =>
        expect(texts(section, 'p').slice(0, 2)).toEqual([
          lede,
          said.whatReadsThem,
        ]),
      )
    },
  )

  it('says what is stored, and what each part is', async () => {
    const { section } = await open({ doubles_offered: true })
    const group = (name: string) =>
      within(section).findByRole('group', { name })

    expect(figures(await group(said.yours))).toEqual(said.stored)
    expect(figures(await group(said.yourBricks))).toEqual(said.storedBricks)
    expect(figures(await group(said.ownSplit))).toEqual(said.shares)
    expect(texts(section, 'h3')).toEqual(said.legends.slice(1, 3))
    // After the two it opens with, and before the status, which is empty.
    expect(texts(section, 'p').slice(2, -1)).toEqual(said.lines)
  })

  it('says when there is no preference, no brick, no split and no double day', async () => {
    const { section } = await open({
      long_ride_day: null,
      rest_day: null,
      long_run_day: null,
      easy_rides: 'outdoor',
      bricks: {},
      split: null,
      split_read: false,
      doubles: [],
      doubles_offered: true,
    })

    expect(
      figures(await within(section).findByRole('group', { name: said.yours })),
    ).toEqual(said.without)
    for (const sentence of said.nothing) {
      expect(within(section).getByText(sentence)).toBeInTheDocument()
    }
  })

  it('says one double threshold day', async () => {
    const { section } = await open({ doubles: ['sun'], doubles_offered: true })
    expect(await within(section).findByText(said.oneDay)).toBeInTheDocument()
  })

  it('lists three double threshold days', async () => {
    const { section } = await open({
      doubles: ['tue', 'thu', 'sat'],
      doubles_offered: true,
    })
    expect(await within(section).findByText(said.threeDays)).toBeInTheDocument()
  })

  it('says to import the history first', async () => {
    const { section } = await open({ athlete: false })
    expect(
      await within(section).findByText(said.importFirst),
    ).toBeInTheDocument()
  })

  it('says a split that is not read, and in the form that it is kept', async () => {
    const { section, user } = await open({ split_read: false })
    expect(await within(section).findByText(said.notRead)).toBeInTheDocument()

    await user.click(within(section).getByRole('button', { name: said.change }))
    expect(within(section).getByText(said.kept)).toBeInTheDocument()
  })

  it('words the form: its days, its kinds of brick and its hints', async () => {
    const { element, form } = await openForm({ doubles_offered: true })

    expect(texts(element, 'legend')).toEqual(said.legends)
    expect(texts(form.getByLabelText(said.longRide), 'option')).toEqual([
      said.noPreference,
      ...said.days,
    ])
    expect(form.getByLabelText(said.restDay)).toHaveAccessibleDescription(
      said.aWish,
    )

    const bricks = form.getByRole('group', { name: said.legends[0] })
    expect(texts(bricks, 'p')).toEqual(said.brickHints)
    expect(texts(bricks, 'label')).toEqual(said.days)
    expect(
      texts(within(bricks).getByLabelText(said.days[6]), 'option'),
    ).toEqual(said.kinds)

    const doubles = form.getByRole('group', { name: said.legends[2] })
    expect(texts(doubles, 'label')).toEqual(said.days)
    expect(
      texts(form.getByRole('group', { name: said.legends[3] }), 'label'),
    ).toEqual(said.places)
  })

  it('words the split: its box, its rule, its shares, and what holds with none', async () => {
    const { user, form } = await openForm()
    const split = form.getByRole('group', { name: said.legends[1] })
    const box = within(split).getByRole('checkbox', { name: said.setOwnSplit })

    expect(texts(split, 'p')[1]).toBe(said.splitHint)
    expect(texts(split, 'label').slice(1)).toEqual(said.shareFields)
    await user.click(box)
    expect(within(split).getByText(said.splitOff)).toBeInTheDocument()
  })

  it('announces that it was saved', async () => {
    const { section, user, form } = await openForm()
    expect(form.getByRole('button', { name: said.cancel })).toBeEnabled()

    await user.click(form.getByRole('button', { name: said.save }))
    await waitFor(() =>
      expect(within(section).getByRole('status')).toHaveTextContent(said.saved),
    )
  })

  it('says a refusal in the server’s sentence, with a stop', async () => {
    const detail = inWords(REFUSED, said.language)
    const { user, form } = await openForm({}, () =>
      Response.json({ detail }, { status: 422 }),
    )
    await user.click(form.getByRole('button', { name: said.save }))
    expect(await form.findByRole('alert')).toHaveTextContent(`${detail}.`)
  })
})
