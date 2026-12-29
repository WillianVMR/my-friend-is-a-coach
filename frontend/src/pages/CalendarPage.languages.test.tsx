import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type {
  Calendar,
  CalendarActivity,
  CalendarEvent,
  CalendarMatch,
  Readiness,
} from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
import { itIs } from '../test/clock'
import { coachOffRoutes } from '../test/coach'
import { calendarExample } from '../test/examples'
import { accountLanguageRoutes, speaking } from '../test/language'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * The Calendar in Portuguese and Spanish, from the made-up example with what
 * it lacks added: a Friday ride that carried out Thursday's late session, a
 * flag, a brick's leg, a broken rule, marks and an event. Titles, names and
 * the server's sentences are as the stubbed server sends them, in English.
 */

const [FIRST, SECOND] = calendarExample.weeks as [
  Calendar['weeks'][number],
  Calendar['weeks'][number],
]
const [PAIR] = calendarExample.matches as [CalendarMatch]
const THURSDAY = FIRST.days[3]!
const [EARLY, LATE] = THURSDAY.planned as [
  (typeof THURSDAY.planned)[number],
  (typeof THURSDAY.planned)[number],
]

const FRIDAY_RIDE: CalendarActivity = {
  id: '019ab2c0-0000-7000-8000-000000000006',
  intervals_id: 'i9100006',
  start_time: '2026-11-27T21:10:00Z',
  sport: 'bike',
  type: 'Ride',
  strength: false,
  name: 'Evening ride',
  seconds: 4200,
  distance_m: 30100,
  load: 70,
  load_source: 'intervals',
  counts: true,
  duplicate_group: null,
  flags: ['power_spike'],
}

const EVENT: CalendarEvent = {
  id: '019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d22',
  name: 'Made-up Club Time Trial',
  priority: 'B',
  discipline: 'cycling',
  state: 'past',
}

const YESTERDAY: Readiness = {
  ...calendarExample.readiness!,
  state: 'amber',
  day: '2026-11-25',
  of_today: false,
  sentence: 'Made-up sentence.',
  label: 'Made-up label.',
}

const FULL: Calendar = {
  ...calendarExample,
  readiness: YESTERDAY,
  weeks: [
    {
      ...FIRST,
      planned: {
        ...FIRST.planned!,
        warnings: [
          {
            invariant: 'W-RAMP',
            case: 'above_max',
            sentence: 'Made-up warning.',
            day: null,
            start: null,
            new: true,
          },
        ],
      },
      days: FIRST.days.map((one) =>
        one.day === '2026-11-26'
          ? {
              ...one,
              events: [EVENT],
              planned: [
                {
                  ...EARLY,
                  title: 'Made-up run',
                  sport: 'run',
                  brick: { leg: 1, legs: 2, kind: 'bike_run' },
                  warned: true,
                },
                LATE,
              ],
            }
          : one.day === '2026-11-27'
            ? { ...one, activities: [FRIDAY_RIDE] }
            : one,
      ),
    },
    SECOND,
  ],
  matches: [
    PAIR,
    {
      session_id: LATE.id,
      session_day: '2026-11-26',
      session_title: 'Endurance ride on the trainer',
      activity_id: FRIDAY_RIDE.id,
      activity_day: '2026-11-27',
      activity_name: 'Evening ride',
      kind: 'exceeded',
      adjacent: true,
      time_ratio: 1.166667,
      load_ratio: 1.346154,
    },
  ],
  missed: [EARLY.id],
}

const SAID = [
  {
    language: 'pt',
    calendar: 'Calendário',
    plannedAndDone: 'Planejado e feito',
    months: ['Outros meses', 'Mês anterior', 'Próximo mês'],
    weeks: ['Outras semanas', 'Semana anterior', 'Próxima semana'],
    today: 'Hoje',
    month: 'novembro de 2026',
    weekColumn: 'Semana',
    untitled: 'Sem título',
    copy: 'Cópia, não conta',
    fromIntervals: 'Carga 38,0*, do Intervals.icu',
    fromIntervalsInWords: 'Carga 38,0, do Intervals.icu',
    plannedRide: 'Pedal planejado',
    plannedRun: 'Corrida planejada',
    brick: 'Brick 1 de 2',
    missedMarks: ['Quebra regra', 'Não feito'],
    adjacentMarks: ['Acima do plano', 'Feito na sexta'],
    adjacentMarksInFull: ['Acima do planejado', 'Feito na sexta'],
    activityMarks: ['Acima do plano', 'Planejado para quinta'],
    plannedAs: 'Planejado como Endurance ride on the trainer',
    flagged: 'Parte do registro está sinalizada',
    unplanned: 'Fora do plano',
    event: ['Prova', 'Prioridade B'],
    weekOf: 'Semana de 23 de nov. de 2026',
    plannedSide: 'Planejado',
    planned: { Treinos: '4', Tempo: '5 h 18 min', Carga: '274,0' },
    doneSide: 'Feito',
    done: {
      Atividades: '4',
      Tempo: '3 h 5 min',
      Carga: '141,5',
      'Calculadas aqui': '1 de 3',
    },
    standing: { Condicionamento: '43,2', Fadiga: '51,0', Forma: '−7,8' },
    asOf: 'Em 25 de nov. de 2026',
    breaks: 'Esta semana quebra uma regra. Ver em Planejamento',
    intensity: 'Intensidade planejada',
    heard: 'Baixa 95%, alvo 93%, faixa de 85% a 97%, dentro da faixa.',
    notes: [
      '* Carga do Intervals.icu, até que o esporte tenha um modelo nosso.',
      '! Uma verificação sinalizou parte do registro. A página da atividade diz qual parte.',
      'Uma cópia é um segundo registro do mesmo treino. Só um deles conta.',
      'Condicionamento, fadiga e forma vão até 25 de nov. de 2026, o dia da última sincronização. Sincronizar na tela Configurações',
    ],
    readiness: 'Prontidão',
    // The month's own full stop closes the sentence: there is one, not two.
    line: 'Prontidão: amarela. De ontem, qua., 25 de nov. Made-up sentence. Made-up label.',
    noActivity: 'Nenhuma atividade',
    shownAbove: 'Mostrado acima.',
    nothingPlanned: 'Nada planejado',
    nothingYet: 'Nada planejado nem registrado ainda.',
    empty:
      'Ainda não há nada para mostrar. Importe primeiro seu histórico do Intervals.icu.',
  },
  {
    language: 'es',
    calendar: 'Calendario',
    plannedAndDone: 'Planificado y hecho',
    months: ['Otros meses', 'Mes anterior', 'Mes siguiente'],
    weeks: ['Otras semanas', 'Semana anterior', 'Semana siguiente'],
    today: 'Hoy',
    month: 'noviembre de 2026',
    weekColumn: 'Semana',
    untitled: 'Sin título',
    copy: 'Copia, no cuenta',
    fromIntervals: 'Carga 38,0*, de Intervals.icu',
    fromIntervalsInWords: 'Carga 38,0, de Intervals.icu',
    plannedRide: 'Bici planificada',
    plannedRun: 'Carrera planificada',
    brick: 'Brick 1 de 2',
    missedMarks: ['Incumple regla', 'No hecha'],
    adjacentMarks: ['Supera el plan', 'Hecha el viernes'],
    adjacentMarksInFull: ['Por encima de lo planificado', 'Hecha el viernes'],
    activityMarks: ['Supera el plan', 'Planificada para el jueves'],
    plannedAs: 'Planificada como Endurance ride on the trainer',
    flagged: 'Parte del registro está señalada',
    unplanned: 'Fuera del plan',
    event: ['Prueba', 'Prioridad B'],
    weekOf: 'Semana del 23 nov 2026',
    plannedSide: 'Planificado',
    planned: { Sesiones: '4', Tiempo: '5 h 18 min', Carga: '274,0' },
    doneSide: 'Hecho',
    done: {
      Actividades: '4',
      Tiempo: '3 h 5 min',
      Carga: '141,5',
      'Calculadas aquí': '1 de 3',
    },
    standing: { 'Condición física': '43,2', Fatiga: '51,0', Forma: '−7,8' },
    asOf: 'El 25 nov 2026',
    breaks: 'Esta semana incumple una regla. Ver en Planificación',
    intensity: 'Intensidad planificada',
    heard: 'Baja 95 %, objetivo 93 %, rango de 85 % a 97 %, dentro del rango.',
    notes: [
      '* Carga de Intervals.icu, hasta que el deporte tenga un modelo nuestro.',
      '! Una comprobación señaló parte del registro. La página de la actividad dice qué parte.',
      'Una copia es un segundo registro del mismo entrenamiento. Solo uno de ellos cuenta.',
      'La condición física, la fatiga y la forma llegan hasta el 25 nov 2026, el día de la última sincronización. Sincronizar en la pantalla Configuración',
    ],
    readiness: 'Disposición',
    line: 'Disposición: amarilla. De ayer, mié, 25 nov. Made-up sentence. Made-up label.',
    noActivity: 'Ninguna actividad',
    shownAbove: 'Se muestra arriba.',
    nothingPlanned: 'Nada planificado',
    nothingYet: 'Aún no hay nada planificado ni registrado.',
    empty:
      'Aún no hay nada que mostrar. Importa primero tu historial de Intervals.icu.',
  },
] as const

/** What an element says, its spaces told as one: Spanish puts a hard one before a percent sign. */
const text = (element: Element) =>
  (element.textContent ?? '').replace(/\s+/g, ' ').trim()

const card = (place: HTMLElement, title: string) =>
  within(place).getByRole('link', { name: title }).closest('li')!

const theDay = (day: string) =>
  document.querySelector<HTMLElement>(`[data-day="${day}"]`)!

describe.each(SAID)('the Calendar in $language', (said) => {
  function open(calendar: Calendar) {
    itIs('2026-11-26')
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30': () =>
        Response.json(calendar),
      'GET /api/v1/calendar?from=2026-11-26&to=2026-11-26': () =>
        Response.json({ ...calendar, weeks: calendar.weeks.slice(0, 1) }),
    })
    renderApp('/calendar')
  }

  it('names the month, the ways to another one and its columns', async () => {
    open(FULL)

    const table = await screen.findByRole('table', { name: said.month })
    expect(
      screen.getByRole('heading', { level: 1, name: said.calendar }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('region', { name: said.plannedAndDone }),
    ).toContainElement(table)
    const [others, before, after] = said.months
    const moves = screen.getByRole('navigation', { name: others })
    expect(within(moves).getByRole('link', { name: before })).toHaveAttribute(
      'href',
      '/calendar?day=2026-10-01',
    )
    expect(within(moves).getByRole('link', { name: after })).toHaveAttribute(
      'href',
      '/calendar?day=2026-12-01',
    )
    expect(
      within(moves).getByRole('link', { name: said.today }),
    ).toBeInTheDocument()
    expect(within(table).getAllByRole('columnheader').at(-1)).toHaveTextContent(
      said.weekColumn,
    )
  })

  it('says what was planned and what was done on the cards of the month', async () => {
    open(FULL)
    await screen.findByRole('table')

    expect(card(theDay('2026-11-23'), 'Morning swim')).toHaveTextContent(
      said.fromIntervals,
    )
    expect(
      within(card(theDay('2026-11-23'), 'Morning swim')).getByText(
        said.unplanned,
      ),
    ).toBeInTheDocument()
    expect(card(theDay('2026-11-24'), 'Indoor Cycling')).toHaveTextContent(
      said.copy,
    )
    expect(card(theDay('2026-11-25'), said.untitled)).toBeInTheDocument()

    const thursday = theDay('2026-11-26')
    const run = within(card(thursday, 'Made-up run'))
    // One phrase in one element, the sport first.
    expect(run.getByText(said.plannedRun)).toBeInTheDocument()
    expect(run.getByText(said.brick)).toBeInTheDocument()
    for (const mark of said.missedMarks)
      expect(run.getByText(mark)).toBeInTheDocument()
    const late = within(card(thursday, 'Endurance ride on the trainer'))
    expect(late.getByText(said.plannedRide)).toBeInTheDocument()
    for (const mark of said.adjacentMarks)
      expect(late.getByText(mark)).toBeInTheDocument()
    const event = within(thursday).getByText(EVENT.name).closest('li')!
    for (const word of said.event)
      expect(within(event).getByText(word)).toBeInTheDocument()

    const ride = within(card(theDay('2026-11-27'), 'Evening ride'))
    for (const mark of said.activityMarks)
      expect(ride.getByText(mark)).toBeInTheDocument()
    expect(ride.getByText(said.plannedAs)).toHaveAttribute(
      'title',
      said.plannedAs,
    )
    expect(ride.getByText(said.flagged)).toBeInTheDocument()
  })

  it('adds a week up, with its zones and the rule it breaks', async () => {
    open(FULL)

    const week = await screen.findByRole('group', { name: said.weekOf })
    const side = (name: string) =>
      figures(within(week).getByRole('group', { name }))
    expect(side(said.plannedSide)).toEqual(said.planned)
    expect(side(said.doneSide)).toEqual(said.done)
    expect(figures(week)).toMatchObject(said.standing)
    expect(within(week).getByText(said.asOf)).toBeInTheDocument()
    expect(text(week)).toContain(said.breaks)
    const zones = within(week).getByRole('group', { name: said.intensity })
    expect(within(zones).getByText(said.heard)).toBeInTheDocument()
  })

  it('says readiness in one line, and once what the marks mean', async () => {
    open(FULL)

    expect(
      text(await screen.findByRole('region', { name: said.readiness })),
    ).toBe(said.line)
    const sync = screen.getByRole('link', {
      name: said.notes[3].split('. ').at(-1)!,
    })
    expect(sync).toHaveAttribute('href', '/settings#intervals')
    const notes = sync.closest('div')!.querySelectorAll('p')
    expect([...notes].map(text)).toEqual(said.notes)
  })

  it('says how to start when there is nothing to show', async () => {
    open({ ...calendarExample, weeks: [] })

    expect(await screen.findByText(said.empty)).toBeInTheDocument()
  })

  it('shows a week as a list on a phone, with room for the longer words', async () => {
    onAPhone()
    open(FULL)

    const today = await screen.findByRole('region', {
      name: new RegExp(`^${said.today} `),
    })
    const [others, before, after] = said.weeks
    const moves = screen.getByRole('navigation', { name: others })
    expect(
      within(moves).getByRole('link', { name: before }),
    ).toBeInTheDocument()
    expect(within(moves).getByRole('link', { name: after })).toBeInTheDocument()

    const late = within(card(today, 'Endurance ride on the trainer'))
    for (const mark of said.adjacentMarksInFull)
      expect(late.getByText(mark)).toBeInTheDocument()
    expect(
      within(theDay('2026-11-26')).getByRole('link', {
        name: said.shownAbove,
      }),
    ).toHaveAttribute('href', '#today')
    expect(
      within(theDay('2026-11-29')).getByText(said.nothingPlanned),
    ).toBeInTheDocument()
    expect(card(theDay('2026-11-23'), 'Morning swim')).toHaveTextContent(
      said.fromIntervalsInWords,
    )
  })

  it('says of a day, on a phone, that it holds nothing', async () => {
    onAPhone()
    open({
      ...calendarExample,
      weeks: [
        {
          ...FIRST,
          planned: null,
          days: FIRST.days.map((one) => ({
            ...one,
            planned: [],
            activities: [],
          })),
        },
      ],
    })

    expect(await screen.findByText(said.nothingYet)).toBeInTheDocument()
    expect(
      within(theDay('2026-11-23')).getByText(said.noActivity),
    ).toBeInTheDocument()
  })
})
