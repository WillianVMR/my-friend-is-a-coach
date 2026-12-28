import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type {
  Plan,
  PlannedWeek,
  PlanSession,
  StoredPlan,
} from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import {
  editOptionsPath,
  nothingToOffer,
  nothingToOfferRoutes,
} from '../../test/editOptions'
import {
  coachExample,
  planExample,
  planWeeksExample,
  publishStatusExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { figures } from '../../test/read'
import { renderApp } from '../../test/render'
import { noReportRoutes } from '../../test/report'
import { wordsNow } from '../../words/catalog'
import { LANGUAGES } from '../../words/language'
import { briefPartWords } from './briefLineWords'
import { longWords } from './planWords'
import { weekWords } from './weekWords'

/**
 * Planning's page and its weeks in Portuguese and Spanish, from the made-up
 * examples with some of them changed. Titles and the server's sentences are as
 * the stubbed server sends them, in English.
 */

const SAID = [
  {
    language: 'pt',
    planning: 'Planejamento',
    importFirst:
      'Importe primeiro o histórico: não há plano sem atleta, e não há atleta antes de chegar algum dado.',
    importOn: 'Importar na tela Configurações',
    weeks: 'Esta semana e a próxima',
    noWeek: 'Nem esta semana nem a próxima foram geradas ainda.',
    generateOne: 'Gerar uma',
    week: 'Semana de 14 de dez. de 2026 a 20 de dez. de 2026',
    inNumbers: 'A semana em números',
    figures: {
      Fase: 'Base',
      Tipo: 'Construção',
      'Carga-alvo': '300,0',
      'Carga-alvo definida por': 'Progressão do plano',
      'Carga planejada': '170,5',
      Tempo: '3 h 30 min',
    },
    bySport: 'A semana por esporte',
    sums: {
      Bike: '3 h 0 minCarga 145,585,7% do tempo',
      Corrida: '30 minCarga 25,014,3% do tempo',
    },
    briefBy: 'Definido por você nas orientações desta semana',
    brief: [
      'Divisão por esporte: bike 85% e corrida 15%',
      'Bricks: quinta-feira, bike e depois corrida; domingo, bike e depois corrida',
      'Motivo: A made-up reason',
    ],
    ownSplit:
      'Planejada com sua própria divisão por esporte: bike 70% e corrida 30%.',
    event: 'Prova C na sexta-feira, 18 de dez. O dia da prova fica livre.',
    leftOut:
      'O brick de quinta-feira (bike e depois corrida) não está nesta semana. ',
    days: 'Dias da semana',
    monday: 'seg., 14 de dez.',
    noSession: 'Nenhum treino',
    brick: 'Brick: bike e depois corrida',
    ride: ['Pedal', 'Brick, trecho 1 de 2', '07:00', '2 h', 'Carga 100,0'],
    run: ['Corrida', 'Brick, trecho 2 de 2', '09:00', '30 min', 'Carga 25,0'],
    ask: 'Perguntar ao treinador sobre isto',
    askRide:
      'Perguntar ao treinador sobre isto: Endurance ride outdoors, no domingo às 07:00',
    doubleDay: 'Dia de limiar duplo',
    double: 'Limiar duplo 2 de 2',
    key: 'Treino-chave',
    marks: ['Alterado à mão', 'Travado', 'Pulado', 'Quebra uma regra'],
    edited: 'Esta semana foi alterada à mão.',
    above: 'Acima do alvo: a carga planejada é maior que a carga-alvo.',
    focus: 'Foco: bike.',
    test: 'Semana de teste: teste de FTP.',
    doubleLeftOut:
      'O dia de limiar duplo de terça-feira não está nesta semana. Made up.',
    thresholds:
      'Esta semana foi feita com limiares que não são mais os atuais. Os alvos dela ficam como foram feitos.',
    eventChanged:
      'A prova mudou desde que esta semana foi gerada. A semana fica como foi feita.',
    eventAgain: ' Gere de novo para planejá-la para a prova atual.',
    goalChanged:
      'O objetivo de limiar mudou desde que esta semana foi gerada. A semana fica como foi feita.',
    goalAgain: ' Gere de novo para planejá-la para o objetivo de limiar atual.',
    nothingPlanned: 'Nenhum treino está planejado nesta semana.',
    generateAgain: 'Para replanejar esta semana, gere-a de novo.',
    hasBegun:
      'Esta semana já começou, por isso não pode ser gerada de novo. Adicione treinos à mão.',
    rules: 'Regras que esta semana quebra',
    weekStays: 'Uma regra quebrada é um aviso: a semana fica como você a fez.',
    history: 'Histórico',
    applyThresholds: 'Aplicar os limiares',
    oneAtATime:
      'Uma alteração de cada vez: primeiro aplique ou cancele a que está na pré-visualização.',
    broken: [
      'Made-up rule.',
      'quarta-feira, 16 de dez.: Made-up rule.',
      'sábado, 19 de dez., 20:30: Made-up rule.',
    ],
  },
  {
    language: 'es',
    planning: 'Planificación',
    importFirst:
      'Importa primero el historial: no hay plan sin atleta, y no hay atleta antes de que llegue algún dato.',
    importOn: 'Importar en la pantalla Configuración',
    weeks: 'Esta semana y la próxima',
    noWeek: 'Ni esta semana ni la próxima se han generado aún.',
    generateOne: 'Generar una',
    week: 'Semana del 14 dic 2026 al 20 dic 2026',
    inNumbers: 'La semana en números',
    figures: {
      Fase: 'Base',
      Tipo: 'Construcción',
      'Carga objetivo': '300,0',
      'Carga objetivo definida por': 'Progresión del plan',
      'Carga planificada': '170,5',
      Tiempo: '3 h 30 min',
    },
    bySport: 'La semana por deporte',
    sums: {
      Bici: '3 h 0 minCarga 145,585,7 % del tiempo',
      Carrera: '30 minCarga 25,014,3 % del tiempo',
    },
    briefBy: 'Definido por ti en las indicaciones de esta semana',
    brief: [
      'Reparto por deporte: bici 85 % y carrera 15 %',
      'Bricks: jueves, bici y luego carrera; domingo, bici y luego carrera',
      'Motivo: A made-up reason',
    ],
    ownSplit:
      'Planificada con tu propio reparto por deporte: bici 70 % y carrera 30 %.',
    event: 'Prueba C el viernes, 18 dic. El día de la prueba queda libre.',
    leftOut:
      'El brick del jueves (bici y luego carrera) no está en esta semana. ',
    days: 'Días de la semana',
    monday: 'lun, 14 dic',
    noSession: 'Ninguna sesión',
    brick: 'Brick: bici y luego carrera',
    ride: ['Bici', 'Brick, segmento 1 de 2', '07:00', '2 h', 'Carga 100,0'],
    run: ['Carrera', 'Brick, segmento 2 de 2', '09:00', '30 min', 'Carga 25,0'],
    ask: 'Preguntar al entrenador sobre esto',
    askRide:
      'Preguntar al entrenador sobre esto: Endurance ride outdoors, el domingo a las 07:00',
    doubleDay: 'Día de doble umbral',
    double: 'Doble umbral 2 de 2',
    key: 'Sesión clave',
    marks: ['Modificada a mano', 'Bloqueada', 'Omitida', 'Incumple una regla'],
    edited: 'Esta semana se modificó a mano.',
    above:
      'Por encima del objetivo: la carga planificada es mayor que la carga objetivo.',
    focus: 'Enfoque: bici.',
    test: 'Semana de test: test de FTP.',
    doubleLeftOut:
      'El día de doble umbral del martes no está en esta semana. Made up.',
    thresholds:
      'Esta semana se hizo con umbrales que ya no son los actuales. Sus objetivos quedan como se hicieron.',
    eventChanged:
      'La prueba cambió desde que se generó esta semana. La semana queda como se hizo.',
    eventAgain: ' Genera de nuevo para planificarla para la prueba actual.',
    goalChanged:
      'El objetivo de umbral cambió desde que se generó esta semana. La semana queda como se hizo.',
    goalAgain:
      ' Genera de nuevo para planificarla para el objetivo de umbral actual.',
    nothingPlanned: 'No hay ninguna sesión planificada en esta semana.',
    generateAgain: 'Para volver a planificar esta semana, genérala de nuevo.',
    hasBegun:
      'Esta semana ya empezó, por eso no se puede generar de nuevo. Añade sesiones a mano.',
    rules: 'Reglas que incumple esta semana',
    weekStays:
      'Una regla incumplida es un aviso: la semana queda como la hiciste.',
    history: 'Historial',
    applyThresholds: 'Aplicar los umbrales',
    oneAtATime:
      'Un cambio a la vez: primero aplica o cancela el que está en la previsualización.',
    broken: [
      'Made-up rule.',
      'miércoles, 16 dic: Made-up rule.',
      'sábado, 19 dic, 20:30: Made-up rule.',
    ],
  },
] as const

const json = (body: unknown) => () => Response.json(body)

/** What an element says, its spaces told as one: Spanish puts a hard one before a percent sign. */
const text = (element: Element | null) =>
  (element?.textContent ?? '').replace(/\s+/g, ' ')

/** The example's second week, of two sports, and its plan made from what the test says changed. */
const WEEK = planWeeksExample.weeks[1]!
const [, RIDE, RUN] = WEEK.sessions

const planOf = (
  changed: Partial<StoredPlan['made_from']>,
  isNext = true,
): Plan => ({
  ...planExample,
  today: '2026-12-14',
  next: {
    week_start: isNext ? WEEK.week_start : '2026-12-21',
    week_end: isNext ? WEEK.week_end : '2026-12-27',
    planned: isNext,
    edited: false,
  },
  plan: {
    ...planExample.plan!,
    week_start: WEEK.week_start,
    is_next: isNext,
    made_from: { ...planExample.plan!.made_from, ...changed },
  },
})

describe.each(SAID)('Planning in $language', (said) => {
  function open(routes: Record<string, () => Response>) {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      'GET /api/v1/publish/status': json(publishStatusExample),
      ...nothingToOfferRoutes,
      ...noReportRoutes,
      ...routes,
    })
    renderApp('/planning')
  }

  /** The section of the example's second week with some of it changed, once it is there. */
  async function openWeek({
    week = {},
    plan = planOf({}),
    routes = {},
  }: {
    week?: Partial<PlannedWeek>
    plan?: Plan
    routes?: Record<string, () => Response>
  } = {}) {
    open({
      'GET /api/v1/plan': json(plan),
      [`GET /api/v1/plan/weeks?from=2026-12-14&to=${plan.next!.week_end}`]:
        json({ weeks: [{ ...WEEK, ...week }] }),
      ...routes,
    })
    return await screen.findByRole('region', { name: said.week })
  }

  const paragraph = (region: HTMLElement, line: string) =>
    Array.from(region.querySelectorAll('p')).filter((one) => text(one) === line)
      .length

  it('is named by the frame’s word, and says to import the history first', async () => {
    open({
      'GET /api/v1/plan': json({
        ...planExample,
        athlete: false,
        today: null,
        next: null,
        plan: null,
      }),
    })

    const link = await screen.findByRole('link', { name: said.importOn })
    expect(link).toHaveAttribute('href', '/settings#intervals')
    expect(text(link.parentElement)).toBe(
      `${said.importFirst} ${said.importOn}`,
    )
    expect(
      screen.getByRole('heading', { level: 1, name: said.planning }),
    ).toBeInTheDocument()
  })

  it('says no week has been generated, with the link to Generate', async () => {
    open({ 'GET /api/v1/plan': json({ ...planExample, plan: null }) })

    const region = await screen.findByRole('region', { name: said.weeks })
    const link = within(region).getByRole('link', { name: said.generateOne })
    expect(link).toHaveAttribute('href', '#generate')
    expect(text(link.parentElement)).toBe(`${said.noWeek} ${said.generateOne}`)
  })

  it('says a week’s figures, its sums by sport and what its brief set', async () => {
    const region = await openWeek()

    expect(
      figures(within(region).getByRole('group', { name: said.inNumbers })),
    ).toEqual(said.figures)
    const sums = figures(
      within(region).getByRole('group', { name: said.bySport }),
    )
    expect(
      Object.fromEntries(
        Object.entries(sums).map(([sport, sum]) => [
          sport,
          sum.replace(/\s/g, ' '),
        ]),
      ),
    ).toEqual(said.sums)
    const brief = within(region).getByRole('list', { name: said.briefBy })
    expect(Array.from(brief.children).map(text)).toEqual(said.brief)
  })

  it('says its split, its event and its brick left out, with the server’s sentences as sent', async () => {
    const region = await openWeek()

    expect(paragraph(region, said.ownSplit)).toBe(1)
    expect(paragraph(region, said.event)).toBe(1)
    expect(paragraph(region, WEEK.limited_by.sentence)).toBe(1)
    expect(paragraph(region, said.leftOut + WEEK.left_out[0]!.sentence)).toBe(1)
  })

  it('says its days, a brick and its legs, and names each button to the coach by its session', async () => {
    const region = await openWeek({
      routes: { 'GET /api/v1/coach': json(coachExample) },
    })

    const days = within(region).getByRole('list', { name: said.days })
    const monday = within(days).getByRole('listitem', { name: said.monday })
    expect(within(monday).getByText(said.noSession)).toBeInTheDocument()
    const legs = within(days).getByRole('list', { name: said.brick })
    const numbers = Array.from(legs.children).map((leg) =>
      Array.from(leg.querySelectorAll('p:has(> span) > span')).map(text),
    )
    expect(numbers).toEqual([said.ride, said.run])
    expect(within(legs).getByText(RIDE!.reason.sentence)).toBeInTheDocument()
    expect(
      await within(legs).findByRole('button', { name: said.askRide }),
    ).toHaveTextContent(said.ask)
  })

  it('says a double threshold day, a key session and the marks', async () => {
    const changed: Partial<PlanSession> = {
      origin: 'manual',
      locked: true,
      skipped: true,
      warned: true,
      key: true,
    }
    const region = await openWeek({
      week: {
        sessions: [
          { ...RIDE!, brick: null, double: { session: 1, sessions: 2 } },
          {
            ...RUN!,
            ...changed,
            brick: null,
            double: { session: 2, sessions: 2 },
          },
        ],
      },
    })

    const pair = within(
      within(region).getByRole('list', { name: said.doubleDay }),
    )
    for (const words of [said.double, said.key, ...said.marks]) {
      expect(pair.getByText(words)).toBeInTheDocument()
    }
  })

  it('says a week changed by hand, above its target, in a focus block, with its test', async () => {
    const region = await openWeek({
      week: {
        edited: true,
        above_target: true,
        focus: 'bike',
        test: { marker: 'ftp', planned: true, sentence: null },
        doubles_left_out: [{ day: 'tue', sentence: 'Made up.' }],
      },
    })

    for (const line of [
      said.edited,
      said.above,
      said.focus,
      said.test,
      said.doubleLeftOut,
    ]) {
      expect(paragraph(region, line)).toBe(1)
    }
  })

  it('says what changed since the week was made, and to generate it again while it is the next', async () => {
    const region = await openWeek({
      plan: planOf({
        thresholds_changed: true,
        event_changed: true,
        goal_changed: true,
      }),
    })

    expect(paragraph(region, said.thresholds)).toBe(1)
    expect(paragraph(region, said.eventChanged + said.eventAgain)).toBe(1)
    expect(paragraph(region, said.goalChanged + said.goalAgain)).toBe(1)
  })

  it('says only that it stays as it was made once the week has begun', async () => {
    const region = await openWeek({
      plan: planOf({ event_changed: true, goal_changed: true }, false),
    })

    expect(paragraph(region, said.eventChanged)).toBe(1)
    expect(paragraph(region, said.goalChanged)).toBe(1)
  })

  it.each([
    ['the week Generate makes', true],
    ['a week that has begun', false],
  ])('says nothing is planned in %s', async (_, isNext) => {
    const region = await openWeek({
      week: { sessions: [] },
      plan: planOf({}, isNext),
    })

    expect(paragraph(region, said.nothingPlanned)).toBe(1)
    expect(paragraph(region, isNext ? said.generateAgain : said.hasBegun)).toBe(
      1,
    )
  })

  it('says the rules a week breaks, each with where it is, and that they are a warning', async () => {
    const rule = {
      invariant: 'made_up',
      case: 'made_up',
      sentence: 'Made-up rule.',
      new: false,
    }
    const region = await openWeek({
      week: {
        warnings: [
          { ...rule, day: null, start: null },
          { ...rule, day: '2026-12-16', start: null },
          { ...rule, day: '2026-12-19', start: '20:30' },
        ],
      },
    })

    const rules = within(region).getByRole('list', { name: said.rules })
    expect(Array.from(rules.children).map(text)).toEqual(said.broken)
    expect(
      within(region).getByRole('heading', { level: 3, name: said.rules }),
    ).toBeInTheDocument()
    expect(paragraph(region, said.weekStays)).toBe(1)
  })

  it('offers the thresholds in force, and says why a button waits; the history is under it', async () => {
    const region = await openWeek({
      plan: planOf({ thresholds_changed: true }),
      routes: {
        [`GET ${editOptionsPath(WEEK.week_start)}`]: json({
          ...nothingToOffer(WEEK.week_start),
          applies_thresholds: true,
        }),
      },
    })

    expect(
      await within(region).findByRole('button', {
        name: said.applyThresholds,
      }),
    ).toBeInTheDocument()
    expect(paragraph(region, said.oneAtATime)).toBe(1)
    expect(
      within(region).getByRole('button', { name: said.history }),
    ).toBeInTheDocument()
  })

  it('shows why a week takes no edit as the server sends it, with the stop the screen gives it', async () => {
    const region = await openWeek({
      routes: {
        [`GET ${editOptionsPath(WEEK.week_start)}`]: json({
          ...nothingToOffer(WEEK.week_start),
          refused: 'Made-up refusal',
        }),
      },
    })

    await waitFor(() => expect(paragraph(region, 'Made-up refusal.')).toBe(1))
  })
})

describe('the reason of a brief', () => {
  it.each(LANGUAGES)(
    'has a name no other line of the brief has, in %s',
    (language) => {
      speaking(language)
      const others = [
        ...Object.values<string>(wordsNow(briefPartWords)),
        ...Object.values<string>(wordsNow(longWords)),
      ]
      expect(others).not.toContain(wordsNow(weekWords).why)
    },
  )
})
