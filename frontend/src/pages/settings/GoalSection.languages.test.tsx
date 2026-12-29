import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import serverWords from '../../../mock/words.json'
import type { Goal, Goals } from '../../api/types'
import { stubBackend } from '../../test/backend'
import { goalsExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'
import type { Language } from '../../words/language'
import { markerName, notPracticedSentence } from './goalWords'

/**
 * The Goal section in Portuguese and Spanish: the base, an event and a marker
 * goal in force, the earlier ones, the two forms and what is announced. Every
 * goal, day and number is made up or the example's. The English is held by
 * the tests of the screen and by `earlierGoals.test.tsx`.
 */

const TRIATHLON = goalsExample.in_force[0]!
const RIDE = goalsExample.earlier[0]!

/** Made up: raise the CSS to 100.5 seconds per 100 m. */
const MARKER: Goal = {
  ...RIDE,
  id: '019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d31',
  type: 'marker',
  state: 'in_force',
  name: null,
  discipline: null,
  sports: ['swim'],
  date: '2027-03-07',
  distance_km: null,
  priority: null,
  light_days: null,
  can_take_back: false,
  marker: 'css',
  target: 100.5,
  focus_weeks: 6,
  block_first_day: '2027-01-25',
  test_week_first_day: '2027-03-01',
  test_week_last_day: '2027-03-07',
  threshold_now: 102,
  reached: false,
}

const NOTE = 'The plan aims at the A event before this one first.'
const TEST_NOTE =
  'Its test week is not a recovery week of the plan towards your A event.'
const REFUSED = 'There is already an event on that day'

/** A sentence of the server's as it sends it in `language`. */
const inWords = (english: string, language: Language) =>
  serverWords.find((one) => one.en === english)![language]

const SAID = [
  {
    language: 'pt',
    section: 'Objetivo',
    lede: [
      'Para o que você treina: as provas e os objetivos de limiar que você define, ou uma base quando não há nenhum.',
      'O plano gerado em Planejamento lê os objetivos.',
    ],
    importFirst:
      'Importe primeiro o histórico, na seção Intervals.icu, acima: não há objetivo sem atleta, e não há atleta antes de chegar algum dado.',
    base: 'Não há nenhuma prova nem nenhum objetivo de limiar definido. O plano segue uma base: treino estruturado, sem nenhuma prova à vista.',
    setEvent: 'Definir uma prova',
    setMarker: 'Definir um objetivo de limiar',
    changeEvent: 'Alterar a prova',
    changeMarker: 'Alterar o objetivo de limiar',
    change: 'Alterar',
    setAside: 'Deixar de lado',
    save: 'Salvar',
    cancel: 'Cancelar',
    theEvent: 'A prova',
    figures: [
      ['Dia', 'domingo, 20 de junho de 2027'],
      ['Modalidade', 'Triathlon'],
      ['Formato', 'Olímpico'],
      ['Natação', '1,5 km'],
      ['Bike', '40 km'],
      ['Corrida', '10 km'],
      ['Distância', '51,5 km'],
      ['Duração', '2:45'],
      ['Prioridade', 'B, 3 dias mais leves antes'],
    ],
    oneLighterDay: 'B, 1 dia mais leve antes',
    notPracticed:
      'Seu perfil não inclui a natação. O plano é feito para os esportes do seu perfil.',
    raceDay: 'Dia da prova: Made-up Lake Triathlon',
    theMarker: 'O objetivo de limiar',
    markerName: 'Melhorar seu CSS',
    markerNames: [
      'Aumentar seu FTP',
      'Melhorar seu ritmo de limiar',
      'Melhorar seu CSS',
    ],
    markerSport: 'EsporteNatação',
    markerSays: [
      'Teste na semana de 1 de mar. de 2027 a 7 de mar. de 2027.',
      'Bloco de foco: 6 semanas, a partir de 25 de jan. de 2027.',
      'Alvo: 1:40,5/100 m. Agora: 1:42/100 m.',
    ],
    reached: 'Alvo: 1:40,5/100 m. Agora: 1:40/100 m. Alcançado.',
    noneNow: 'Alvo: 1:40,5/100 m.',
    earlier: 'Objetivos anteriores',
    lines: [
      'Triathlon, Meia distância (natação 1,9 km, bike 90 km, corrida 21,1 km), 20 de jun. de 2027, já passou',
      'Triathlon, Olímpico, 20 de jun. de 2027, deixado de lado',
      'Ciclismo, 7 de mar. de 2027, 4 dias mais leves antes, deixado de lado',
      'Ciclismo, 7 de mar. de 2027, 1 dia mais leve antes, em vigor',
      'Natação, dia do teste: 7 de mar. de 2027, deixado de lado',
      'em vigor',
    ],
    takeBack: ['Retomar: Made-up Hill Climb', 'Retomar: Melhorar seu CSS'],
    saved: 'Salvo.',
    wasSetAside: 'Objetivo deixado de lado.',
    wasTakenBack: 'Objetivo retomado.',
    eventForm: {
      labels: ['Nome', 'Dia', 'Distância, em km', 'Duração'],
      groups: ['Modalidade', 'Prioridade'],
      duration: 'Horas e minutos, como 5:30.',
      priority:
        'No plano, uma prova A tem um polimento completo. Uma prova B tem alguns dias mais leves antes dela, e o dia da prova fica livre. O dia de uma prova C fica livre e, fora isso, você treina normalmente no resto da semana.',
      triathlon: 'Triathlon',
      formats: [
        'Sprint natação 0,75 km, bike 20 km, corrida 5 km',
        'Olímpico natação 1,5 km, bike 40 km, corrida 10 km',
        'Meia distância natação 1,9 km, bike 90 km, corrida 21,1 km',
        'Distância completa natação 3,8 km, bike 180 km, corrida 42,2 km',
        'Personalizado Sua própria distância para cada trecho',
      ],
      custom: /^Personalizado/,
      triathlonLabels: [
        'Nome',
        'Dia',
        'Natação, em km',
        'Bike, em km',
        'Corrida, em km',
        'Duração',
      ],
      triathlonGroups: [
        'Modalidade',
        'Formato',
        'Prioridade',
        'Dias mais leves antes',
      ],
      triathlonDuration:
        'Opcional para um triathlon. Horas e minutos, como 5:30.',
      lighterDays:
        'Os dias logo antes de uma prova B só têm treinos leves e curtos.',
    },
    markerForm: {
      groups: ['Limiar que você quer melhorar', 'Bloco de foco'],
      choices: [
        'FTP da bike',
        'Ritmo de limiar da corrida',
        'CSS da natação',
        '6 semanas',
        '7 semanas',
        '8 semanas',
      ],
      labels: [
        'Alvo (opcional), em watts',
        'Alvo (opcional), por quilômetro',
        'Alvo (opcional), por 100 m',
      ],
      day: 'Semana de teste',
      hint: 'O dia indica uma semana: o teste é planejado nessa semana, não exatamente nesse dia.',
    },
    allNotPracticed: [
      'Seu perfil não inclui a bike. O plano é feito para os esportes do seu perfil.',
      'Seu perfil não inclui a corrida. O plano é feito para os esportes do seu perfil.',
      'Seu perfil não inclui a natação. O plano é feito para os esportes do seu perfil.',
      'Seu perfil não inclui a bike nem a corrida. O plano é feito para os esportes do seu perfil.',
      'Seu perfil não inclui a bike nem a natação. O plano é feito para os esportes do seu perfil.',
      'Seu perfil não inclui a corrida nem a natação. O plano é feito para os esportes do seu perfil.',
      'Seu perfil não inclui a bike, a corrida nem a natação. O plano é feito para os esportes do seu perfil.',
    ],
  },
  {
    language: 'es',
    section: 'Objetivo',
    lede: [
      'Para qué entrenas: las pruebas y los objetivos de umbral que defines, o una base cuando no hay ninguno.',
      'El plan generado en Planificación lee los objetivos.',
    ],
    importFirst:
      'Importa primero el historial, en la sección Intervals.icu, más arriba: no hay objetivo sin atleta, y no hay atleta antes de que llegue algún dato.',
    base: 'No hay ninguna prueba ni ningún objetivo de umbral definido. El plan sigue una base: entrenamiento estructurado, sin ninguna prueba a la vista.',
    setEvent: 'Definir una prueba',
    setMarker: 'Definir un objetivo de umbral',
    changeEvent: 'Modificar la prueba',
    changeMarker: 'Modificar el objetivo de umbral',
    change: 'Modificar',
    setAside: 'Dejar de lado',
    save: 'Guardar',
    cancel: 'Cancelar',
    theEvent: 'La prueba',
    figures: [
      ['Día', 'domingo, 20 de junio de 2027'],
      ['Disciplina', 'Triatlón'],
      ['Formato', 'Olímpico'],
      ['Natación', '1,5 km'],
      ['Bici', '40 km'],
      ['Carrera a pie', '10 km'],
      ['Distancia', '51,5 km'],
      ['Duración', '2:45'],
      ['Prioridad', 'B, 3 días más suaves antes'],
    ],
    oneLighterDay: 'B, 1 día más suave antes',
    notPracticed:
      'Tu perfil no incluye la natación. El plan se hace para los deportes de tu perfil.',
    raceDay: 'Día de la prueba: Made-up Lake Triathlon',
    theMarker: 'El objetivo de umbral',
    markerName: 'Mejorar tu CSS',
    markerNames: ['Subir tu FTP', 'Mejorar tu ritmo umbral', 'Mejorar tu CSS'],
    markerSport: 'DeporteNatación',
    markerSays: [
      'Test en la semana del 1 mar 2027 al 7 mar 2027.',
      'Bloque de enfoque: 6 semanas, a partir del 25 ene 2027.',
      'Valor objetivo: 1:40,5/100 m. Ahora: 1:42/100 m.',
    ],
    reached: 'Valor objetivo: 1:40,5/100 m. Ahora: 1:40/100 m. Alcanzado.',
    noneNow: 'Valor objetivo: 1:40,5/100 m.',
    earlier: 'Objetivos anteriores',
    lines: [
      'Triatlón, Media distancia (natación 1,9 km, bici 90 km, carrera a pie 21,1 km), 20 jun 2027, ya pasó',
      'Triatlón, Olímpico, 20 jun 2027, dejado de lado',
      'Ciclismo, 7 mar 2027, 4 días más suaves antes, dejado de lado',
      'Ciclismo, 7 mar 2027, 1 día más suave antes, vigente',
      'Natación, día del test: 7 mar 2027, dejado de lado',
      'vigente',
    ],
    takeBack: ['Retomar: Made-up Hill Climb', 'Retomar: Mejorar tu CSS'],
    saved: 'Guardado.',
    wasSetAside: 'Objetivo dejado de lado.',
    wasTakenBack: 'Objetivo retomado.',
    eventForm: {
      labels: ['Nombre', 'Día', 'Distancia, en km', 'Duración'],
      groups: ['Disciplina', 'Prioridad'],
      duration: 'Horas y minutos, como 5:30.',
      priority:
        'En el plan, una prueba A tiene un afinamiento completo. Una prueba B tiene algunos días más suaves antes de ella, y el día de la prueba queda libre. El día de una prueba C queda libre y, por lo demás, entrenas con normalidad el resto de la semana.',
      triathlon: 'Triatlón',
      formats: [
        'Sprint natación 0,75 km, bici 20 km, carrera a pie 5 km',
        'Olímpico natación 1,5 km, bici 40 km, carrera a pie 10 km',
        'Media distancia natación 1,9 km, bici 90 km, carrera a pie 21,1 km',
        'Distancia completa natación 3,8 km, bici 180 km, carrera a pie 42,2 km',
        'Personalizado Tu propia distancia para cada segmento',
      ],
      custom: /^Personalizado/,
      triathlonLabels: [
        'Nombre',
        'Día',
        'Natación, en km',
        'Bici, en km',
        'Carrera a pie, en km',
        'Duración',
      ],
      triathlonGroups: [
        'Disciplina',
        'Formato',
        'Prioridad',
        'Días más suaves antes',
      ],
      triathlonDuration:
        'Opcional para un triatlón. Horas y minutos, como 5:30.',
      lighterDays:
        'Los días justo antes de una prueba B solo tienen sesiones suaves y cortas.',
    },
    markerForm: {
      groups: ['Umbral que quieres mejorar', 'Bloque de enfoque'],
      choices: [
        'FTP de la bici',
        'Ritmo umbral de la carrera a pie',
        'CSS de la natación',
        '6 semanas',
        '7 semanas',
        '8 semanas',
      ],
      labels: [
        'Valor objetivo (opcional), en vatios',
        'Valor objetivo (opcional), por kilómetro',
        'Valor objetivo (opcional), por 100 m',
      ],
      day: 'Semana de test',
      hint: 'El día indica una semana: el test se planifica en esa semana, no exactamente ese día.',
    },
    allNotPracticed: [
      'Tu perfil no incluye la bici. El plan se hace para los deportes de tu perfil.',
      'Tu perfil no incluye la carrera a pie. El plan se hace para los deportes de tu perfil.',
      'Tu perfil no incluye la natación. El plan se hace para los deportes de tu perfil.',
      'Tu perfil no incluye la bici ni la carrera a pie. El plan se hace para los deportes de tu perfil.',
      'Tu perfil no incluye la bici ni la natación. El plan se hace para los deportes de tu perfil.',
      'Tu perfil no incluye la carrera a pie ni la natación. El plan se hace para los deportes de tu perfil.',
      'Tu perfil no incluye la bici, la carrera a pie ni la natación. El plan se hace para los deportes de tu perfil.',
    ],
  },
] as const

/** No goal in force. */
const BASE: Partial<Goals> = {
  in_force: [],
  base: {
    ...RIDE,
    id: null,
    type: 'base',
    state: 'in_force',
    name: null,
    discipline: null,
    date: null,
    distance_km: null,
    priority: null,
    light_days: null,
    can_take_back: false,
  },
}

const answering = (changes: Partial<Goals>) => () =>
  Response.json({ ...goalsExample, ...changes })

describe.each(SAID)('the goal in $language', (said) => {
  /** The section with these goals, and `after` as the answer to any write. */
  async function open(
    changes: Partial<Goals>,
    after: () => Response = answering(changes),
  ) {
    speaking(said.language)
    stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/goals': answering(changes),
      'POST /api/v1/goals': after,
      [`PUT /api/v1/goals/${TRIATHLON.id}`]: after,
      [`PUT /api/v1/goals/${RIDE.id}`]: after,
    })
    renderApp('/settings')
    const section = await screen.findByRole('region', { name: said.section })
    return { section, user: userEvent.setup() }
  }

  const texts = (inside: Element, selector: string) =>
    Array.from(inside.querySelectorAll(selector), (one) => one.textContent)

  it('says what it is, and the base when no goal is set', async () => {
    const { section } = await open(BASE)
    await within(section).findByText(said.base)

    expect(texts(section, 'p').slice(0, 3)).toEqual([...said.lede, said.base])
    expect(texts(section, 'button').slice(0, 2)).toEqual([
      said.setEvent,
      said.setMarker,
    ])
  })

  it('says to import the history first', async () => {
    const { section } = await open({ today: null })
    expect(
      await within(section).findByText(said.importFirst),
    ).toBeInTheDocument()
  })

  it('says an event in force, with the server’s sentence as it comes', async () => {
    const note = inWords(NOTE, said.language)
    const { section } = await open({
      in_force: [
        { ...TRIATHLON, priority: 'B', light_days: 3, not_planned_yet: note },
      ],
    })
    const event = await within(section).findByRole('group', {
      name: TRIATHLON.name!,
    })

    const figures = within(event).getByRole('group', { name: said.theEvent })
    expect(
      Array.from(figures.querySelectorAll('dl > div'), (one) =>
        Array.from(one.children, (part) => part.textContent),
      ),
    ).toEqual(said.figures)
    expect(texts(event, 'p').slice(0, 2)).toEqual([said.notPracticed, note])
    expect(
      within(event).getByRole('link', { name: said.raceDay }),
    ).toHaveAttribute('href', `/calendar/event/${TRIATHLON.id}`)
    expect(texts(event, 'button')).toEqual([said.change, said.setAside])
  })

  it('says one lighter day of an event', async () => {
    const { section } = await open({
      in_force: [{ ...TRIATHLON, priority: 'B', light_days: 1 }],
    })
    expect(
      await within(section).findByText(said.oneLighterDay),
    ).toBeInTheDocument()
  })

  it.each([
    { now: 102, reached: false, last: said.markerSays[2] },
    { now: 100, reached: true, last: said.reached },
    { now: null, reached: null, last: said.noneNow },
  ])(
    'says a marker goal in force, the threshold now $now',
    async ({ now, reached, last }) => {
      const note = inWords(TEST_NOTE, said.language)
      const { section } = await open({
        in_force: [
          { ...MARKER, threshold_now: now, reached, test_week_note: note },
        ],
      })
      const goal = await within(section).findByRole('group', {
        name: said.markerName,
      })

      expect(
        within(goal).getByRole('group', { name: said.theMarker }),
      ).toHaveTextContent(said.markerSport)
      expect(texts(goal, 'p')).toEqual([
        ...said.markerSays.slice(0, 2),
        last,
        note,
      ])
    },
  )

  it('names a marker goal by its threshold', () => {
    speaking(said.language)
    expect((['ftp', 'threshold_pace', 'css'] as const).map(markerName)).toEqual(
      said.markerNames,
    )
  })

  it('has a sentence for every choice of sports the profile does not name', () => {
    speaking(said.language)
    expect(notPracticedSentence([])).toBeNull()
    expect(
      (
        [
          ['bike'],
          ['run'],
          ['swim'],
          ['bike', 'run'],
          ['bike', 'swim'],
          ['run', 'swim'],
          ['bike', 'run', 'swim'],
        ] as const
      ).map((sports) => notPracticedSentence([...sports])),
    ).toEqual(said.allNotPracticed)
  })

  it('says what each earlier goal was, and whose Take back is', async () => {
    const past = { can_take_back: false, light_days: null }
    const { section } = await open({
      earlier: [
        {
          ...TRIATHLON,
          ...past,
          id: '1',
          state: 'past',
          format: 'half',
          legs: { swim_km: 1.9, bike_km: 90, run_km: 21.1 },
        },
        { ...TRIATHLON, ...past, id: '2', state: 'set_aside', legs: null },
        RIDE,
        {
          ...RIDE,
          id: '3',
          state: 'in_force',
          light_days: 1,
          can_take_back: false,
        },
        { ...MARKER, id: '4', state: 'set_aside', can_take_back: true },
        { ...MARKER, id: '5', sports: [], date: null },
      ],
    })
    await within(section).findByText(said.earlier)
    const list = section.querySelector('details ul')!

    expect(
      Array.from(list.children, (item) => item.children[1]!.textContent),
    ).toEqual(said.lines)
    expect(texts(list, 'button')).toEqual(said.takeBack)
  })

  it('announces what was done', async () => {
    const { section, user } = await open({})
    const button = (name: string) =>
      within(section).findByRole('button', { name })
    await button(said.change)
    const status = within(section).getByRole('status')

    await user.click(await button(said.change))
    await user.click(await button(said.save))
    await waitFor(() => expect(status).toHaveTextContent(said.saved))

    await user.click(await button(said.setAside))
    await waitFor(() => expect(status).toHaveTextContent(said.wasSetAside))

    // Setting it aside opened the earlier goals.
    await user.click(await button(said.takeBack[0]))
    await waitFor(() => expect(status).toHaveTextContent(said.wasTakenBack))
  })

  it('says a refusal in the server’s sentence, with a stop', async () => {
    const detail = inWords(REFUSED, said.language)
    const { section, user } = await open({}, () =>
      Response.json({ detail }, { status: 409 }),
    )
    await user.click(
      await within(section).findByRole('button', { name: said.setAside }),
    )
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      `${detail}.`,
    )
  })

  const fieldLabels = (form: HTMLElement) => texts(form, 'label[for]')

  it('words the form of an event, and of a triathlon', async () => {
    const { section, user } = await open(BASE)
    await user.click(
      await within(section).findByRole('button', { name: said.setEvent }),
    )
    const words = said.eventForm
    const element = within(section).getByRole('form', { name: said.setEvent })
    const form = within(element)

    expect(fieldLabels(element)).toEqual(words.labels)
    expect(texts(element, 'legend')).toEqual(words.groups)
    expect(form.getByLabelText(words.labels[3])).toHaveAccessibleDescription(
      words.duration,
    )
    expect(
      form.getByRole('group', { name: words.groups[1] }),
    ).toHaveAccessibleDescription(words.priority)
    expect(texts(element, 'button')).toEqual([said.save, said.cancel])

    await user.click(form.getByRole('radio', { name: words.triathlon }))
    expect(
      texts(
        form.getByRole('group', { name: words.triathlonGroups[1] }),
        'label',
      ),
    ).toEqual(words.formats)
    await user.click(form.getByRole('radio', { name: words.custom }))
    await user.click(form.getByRole('radio', { name: 'B' }))
    expect(fieldLabels(element)).toEqual(words.triathlonLabels)
    expect(texts(element, 'legend')).toEqual(words.triathlonGroups)
    expect(
      form.getByLabelText(words.triathlonLabels[5]),
    ).toHaveAccessibleDescription(words.triathlonDuration)
    expect(
      form.getByRole('group', { name: words.triathlonGroups[3] }),
    ).toHaveAccessibleDescription(words.lighterDays)
  })

  it('words the form of a marker goal', async () => {
    const { section, user } = await open(BASE)
    await user.click(
      await within(section).findByRole('button', { name: said.setMarker }),
    )
    const words = said.markerForm
    const element = within(section).getByRole('form', { name: said.setMarker })
    const form = within(element)

    expect(texts(element, 'legend')).toEqual(words.groups)
    expect(texts(element, 'fieldset label')).toEqual(words.choices)
    expect(form.getByLabelText(words.day)).toHaveAccessibleDescription(
      words.hint,
    )
    expect(texts(element, 'button')).toEqual([said.save, said.cancel])
    for (const [index, label] of words.labels.entries()) {
      await user.click(form.getByRole('radio', { name: words.choices[index] }))
      expect(fieldLabels(element)).toEqual([words.day, label])
    }
  })

  it('names the form of a goal being changed', async () => {
    const { section, user } = await open({ in_force: [TRIATHLON, MARKER] })
    const changes = await within(section).findAllByRole('button', {
      name: said.change,
    })
    await user.click(changes[0]!)
    expect(
      within(section).getByRole('form', { name: said.changeEvent }),
    ).toBeInTheDocument()
    await user.click(within(section).getByRole('button', { name: said.change }))
    expect(
      within(section).getByRole('form', { name: said.changeMarker }),
    ).toBeInTheDocument()
  })
})
