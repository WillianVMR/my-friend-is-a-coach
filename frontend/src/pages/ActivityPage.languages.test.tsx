import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { ActivityDetail } from '../api/types'
import { besideAnActivity } from '../test/activityPage'
import { loggedIn, stubBackend } from '../test/backend'
import { coachOffRoutes } from '../test/coach'
import {
  activityExample,
  activityRunExample,
  coachConversationExample,
  coachExample,
} from '../test/examples'
import { accountLanguageRoutes, speaking } from '../test/language'
import { figures } from '../test/read'
import { renderApp } from '../test/render'

/**
 * The page of an activity in Portuguese and Spanish, from the made-up
 * examples with some of each changed. Names and titles are as the stubbed
 * server sends them, in English.
 */

const PAGE = `/calendar/activity/${activityExample.id}`

const SAID = [
  {
    language: 'pt',
    settings: 'Configurações',
    back: 'Voltar ao calendário',
    what: 'Pedal virtual · ter., 24 de nov. de 2026, 06:05 · Em ambiente fechado · Zwift',
    outdoors:
      'Corrida · qui., 26 de nov. de 2026, 06:30 · Ao ar livre · Garmin fenix 6',
    numbers: 'Números',
    ride: {
      'Tempo em movimento': '1 h',
      'Do início ao fim': '1 h 2 min',
      Distância: '31,3 km',
      'Frequência cardíaca média': '141 bpm',
      'Potência média': '182 W',
      'Potência normalizada': '195 W (Intervals.icu 197 W)',
      Carga: '61,5 (Intervals.icu 64,0)',
      'FTP usado': '240 W, o seu',
    },
    twoFtps:
      'Intervals.icu calculou a carga com o próprio FTP, por isso as duas cargas diferem onde os FTPs diferem.',
    byHeartRate: {
      Carga: '72,4 (carga por frequência cardíaca do Intervals.icu: 71,0)',
      'LTHR usado': '162 bpm, o seu',
      'Frequência cardíaca máxima usada': '186 bpm, a sua',
      'Frequência cardíaca em repouso usada':
        '48 bpm, dos dados de bem-estar do dia',
    },
    notCounted: {
      Carga: '55,0, do Intervals.icu',
      'Nossa carga por ritmo': '58,2 (carga por ritmo do Intervals.icu: 57,0)',
      'Ritmo de limiar usado': '4:30/km, do Intervals.icu',
    },
    needsPace:
      'Nossa carga por ritmo não conta até que seu próprio ritmo de limiar esteja em vigor neste dia. Defina-o em Configurações.',
    plannedAs: 'Planejado como',
    planned: {
      'Tempo planejado': '1 h 3 min 95,2% feito',
      'Carga planejada': '72,5 84,8% feita',
    },
    // The month brings its own full stop before the comma.
    plannedFor:
      'Planejado para segunda-feira, 23 de nov., não para o dia em que foi feito.',
    unplanned: 'Fora do plano',
    flagged: 'Sinalizado no registro',
    flags: [
      'Nenhuma frequência cardíaca foi lida de 0:10:15 a 0:11:02. Apenas sinalizado: nenhum número nosso depende disso por enquanto.',
      'Nada foi registrado de 0:20:04 a 0:21:31, enquanto a distância continuava aumentando. Apenas sinalizado: nenhum número nosso depende disso por enquanto.',
      'Potência alta demais para ser real aos 0:31:07. Fica fora da curva de potência, onde conta como ausência de potência.',
    ],
    others: 'Outros registros deste treino',
    other: 'Indoor Cycling Pedal · 06:04 · Garmin fenix 6 · Não conta',
    untitled: 'Sem título',
    setAside: 'Não conta: outro registro deste treino conta.',
    which: 'Qual registro conta',
    byTheRules:
      'As regras contam outro registro deste treino. Você pode anular a decisão delas.',
    countThis: 'Contar este em vez do outro',
    notACopy: 'Não é uma cópia',
    chosen: 'Você escolheu este registro como o que conta.',
    letTheRules: 'Deixar as regras decidirem',
    activity: 'Atividade',
    open: 'Abrir no Intervals.icu',
    ask: 'Perguntar ao treinador sobre isto',
    attached: 'Treinos anexados',
  },
  {
    language: 'es',
    settings: 'Configuración',
    back: 'Volver al calendario',
    what: 'Bici virtual · mar, 24 nov 2026, 06:05 · En interior · Zwift',
    outdoors:
      'Carrera · jue, 26 nov 2026, 06:30 · Al aire libre · Garmin fenix 6',
    numbers: 'Números',
    ride: {
      'Tiempo en movimiento': '1 h',
      'De principio a fin': '1 h 2 min',
      Distancia: '31,3 km',
      'Frecuencia cardíaca media': '141 bpm',
      'Potencia media': '182 W',
      'Potencia normalizada': '195 W (Intervals.icu 197 W)',
      Carga: '61,5 (Intervals.icu 64,0)',
      'FTP usado': '240 W, el tuyo',
    },
    twoFtps:
      'Intervals.icu calculó su carga con su propio FTP, por eso las dos cargas difieren donde difieren los FTP.',
    byHeartRate: {
      Carga: '72,4 (carga por frecuencia cardíaca de Intervals.icu: 71,0)',
      'LTHR usado': '162 bpm, el tuyo',
      'Frecuencia cardíaca máxima usada': '186 bpm, la tuya',
      'Frecuencia cardíaca en reposo usada':
        '48 bpm, de los datos de bienestar del día',
    },
    notCounted: {
      Carga: '55,0, de Intervals.icu',
      'Nuestra carga por ritmo':
        '58,2 (carga por ritmo de Intervals.icu: 57,0)',
      'Ritmo umbral usado': '4:30/km, de Intervals.icu',
    },
    needsPace:
      'Nuestra carga por ritmo no cuenta hasta que tu propio ritmo umbral esté vigente este día. Defínelo en Configuración.',
    plannedAs: 'Planificada como',
    planned: {
      'Tiempo planificado': '1 h 3 min 95,2 % hecho',
      'Carga planificada': '72,5 84,8 % hecha',
    },
    plannedFor:
      'Planificada para el lunes, 23 nov, no para el día en que se hizo.',
    unplanned: 'Fuera del plan',
    flagged: 'Señalado en el registro',
    flags: [
      'No se leyó ninguna frecuencia cardíaca de 0:10:15 a 0:11:02. Solo señalado: ningún número nuestro depende de ello por ahora.',
      'No se registró nada de 0:20:04 a 0:21:31, mientras la distancia seguía aumentando. Solo señalado: ningún número nuestro depende de ello por ahora.',
      'Potencia demasiado alta para ser real a los 0:31:07. Queda fuera de la curva de potencia, donde cuenta como ausencia de potencia.',
    ],
    others: 'Otros registros de este entrenamiento',
    other: 'Indoor Cycling Bici · 06:04 · Garmin fenix 6 · No cuenta',
    untitled: 'Sin título',
    setAside: 'No cuenta: cuenta otro registro de este entrenamiento.',
    which: 'Qué registro cuenta',
    byTheRules:
      'Las reglas cuentan otro registro de este entrenamiento. Puedes anular su decisión.',
    countThis: 'Contar este en lugar del otro',
    notACopy: 'No es una copia',
    chosen: 'Elegiste este registro como el que cuenta.',
    letTheRules: 'Dejar que decidan las reglas',
    activity: 'Actividad',
    open: 'Abrir en Intervals.icu',
    ask: 'Preguntar al entrenador sobre esto',
    attached: 'Entrenamientos adjuntos',
  },
] as const

/** What an element says, its spaces told as one: Spanish puts a hard one before a percent sign. */
const text = (element: Element) =>
  (element.textContent ?? '').replace(/\s+/g, ' ').trim()

/** The figures of a list, told the same way. */
const told = (list: HTMLElement) =>
  Object.fromEntries(
    Object.entries(figures(list)).map(([name, value]) => [
      name,
      value.replace(/\s+/g, ' '),
    ]),
  )

describe.each(SAID)('the page of an activity in $language', (said) => {
  type Routes = Parameters<typeof stubBackend>[0]

  function backend(routes: Routes) {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      ...routes,
    })
    renderApp(PAGE)
  }

  /** The page with some of `activity` changed; every one answers at the same address. */
  const open = (
    changes: Partial<ActivityDetail>,
    activity = activityExample,
    routes: Routes = {},
  ) =>
    backend({
      [`GET /api/v1/activities/${activityExample.id}`]: () =>
        Response.json({ ...activity, ...changes }),
      ...besideAnActivity(activity.id),
      ...routes,
    })

  const numbers = () => screen.findByRole('group', { name: said.numbers })

  it('says what it was, its numbers and the other recording', async () => {
    open({ ftp: 240, ftp_source: 'ours' })

    expect(told(await numbers())).toEqual(said.ride)
    expect(screen.getByText(said.what)).toBeInTheDocument()
    expect(screen.getByText(said.twoFtps)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: said.back })).toHaveAttribute(
      'href',
      '/calendar?day=2026-11-24',
    )
    const others = screen.getByRole('region', { name: said.others })
    expect(text(within(others).getByRole('listitem'))).toBe(said.other)
    expect(screen.getByRole('link', { name: said.open })).toBeInTheDocument()
  })

  it('says whose each heart rate is, in the form its row takes', async () => {
    open({
      load: 72.4,
      hr_load: 72.4,
      load_lthr: 162,
      load_max_hr: 186,
      load_rest_hr: 48,
      hr_source: 'ours',
      hr_load_counts: true,
      intervals_hr_load: 71,
    })

    expect(told(await numbers())).toMatchObject(said.byHeartRate)
  })

  it('says why a load of ours from pace is not counted, and names the screen', async () => {
    open(
      {
        load: 55,
        load_source: 'intervals',
        intervals_pace_load: 57,
        threshold_pace_source: 'intervals',
      },
      activityRunExample,
    )

    expect(told(await numbers())).toMatchObject(said.notCounted)
    expect(screen.getByText(said.outdoors)).toBeInTheDocument()
    expect(screen.getByText(said.needsPace)).toBeInTheDocument()
    expect(said.needsPace).toContain(said.settings)
  })

  it('says what it was planned as, and for which other day', async () => {
    open({
      planned: {
        ...activityExample.planned!,
        session_day: '2026-11-23',
        adjacent: true,
      },
    })

    const plan = await screen.findByRole('region', { name: said.plannedAs })
    expect(told(plan)).toEqual(said.planned)
    expect(within(plan).getByText(said.plannedFor)).toBeInTheDocument()
  })

  it('says what a check flagged, at a time and from one to another', async () => {
    open({
      planned: null,
      unplanned: true,
      flags: [
        {
          kind: 'hr_dropout',
          start_seconds: 615,
          end_seconds: 662,
          left_out_of: [],
        },
        {
          kind: 'gap',
          start_seconds: 1204,
          end_seconds: 1291,
          left_out_of: [],
        },
        {
          kind: 'power_spike',
          start_seconds: 1867,
          end_seconds: 1867,
          left_out_of: ['power_curve'],
        },
      ],
    })

    const flagged = await screen.findByRole('region', { name: said.flagged })
    expect(within(flagged).getAllByRole('listitem').map(text)).toEqual(
      said.flags,
    )
    expect(screen.getByText(said.unplanned)).toBeInTheDocument()
  })

  it('says which recording counts, and what was chosen', async () => {
    const user = userEvent.setup()
    open({ name: null, counts: false }, activityExample, {
      [`POST /api/v1/activities/${activityExample.id}/dedup`]: () =>
        Response.json({ ...activityExample, choice: 'counts' }),
    })

    const which = await screen.findByRole('region', { name: said.which })
    expect(
      screen.getByRole('heading', { level: 1, name: said.untitled }),
    ).toBeInTheDocument()
    expect(screen.getByRole('note')).toHaveTextContent(said.setAside)
    expect(within(which).getByText(said.byTheRules)).toBeInTheDocument()
    expect(
      within(which).getByRole('button', { name: said.notACopy }),
    ).toBeEnabled()

    await user.click(
      within(which).getByRole('button', { name: said.countThis }),
    )

    expect(await within(which).findByText(said.chosen)).toBeInTheDocument()
    expect(
      within(which).getByRole('button', { name: said.letTheRules }),
    ).toBeEnabled()
  })

  it('names the page when the activity cannot be shown', async () => {
    backend({
      [`GET /api/v1/activities/${activityExample.id}`]: () =>
        Response.json({ detail: 'Made-up sentence' }, { status: 404 }),
    })

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Made-up sentence.',
    )
    expect(
      screen.getByRole('heading', { level: 1, name: said.activity }),
    ).toBeInTheDocument()
  })

  it('names an activity with no name the same on the coach’s chip', async () => {
    const user = userEvent.setup()
    open({ name: null }, activityExample, {
      'GET /api/v1/coach': () => Response.json(coachExample),
      'GET /api/v1/coach/conversations': () =>
        Response.json({ conversations: [] }),
      [`GET /api/v1/coach/conversations/${coachConversationExample.id}`]: () =>
        Response.json(coachConversationExample),
    })
    await screen.findByRole('heading', { level: 1, name: said.untitled })

    await user.click(await screen.findByRole('button', { name: said.ask }))

    const attached = await screen.findByRole('list', { name: said.attached })
    expect(within(attached).getByText(said.untitled)).toBeInTheDocument()
  })
})
