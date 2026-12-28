import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  AdaptationPlanning,
  AdaptationReport,
  ReportCarried,
  ReportLoad,
} from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import { nothingToOfferRoutes } from '../../test/editOptions'
import {
  adaptationPlanningExample,
  planExample,
  publishStatusExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { noReport, REPORT_READ, REPORT_RUN } from '../../test/report'

/**
 * The weekly report in Portuguese and Spanish, from the example of
 * GET /adaptation/planning, whose numbers are made up. Titles, a template's
 * name and the server's sentences are as the stubbed server sends them, in
 * English. Every form of its lines in English is in `ReportBlock.test.tsx`.
 */

/** The space Spanish puts before a percent sign, which does not break. */
const NBSP = '\u00a0'

const REPORT = adaptationPlanningExample.report!
const [SESSION] = REPORT.sessions
const [UNPLANNED] = REPORT.unplanned
const sentenceOf = (part: AdaptationReport['changes'][number]['part']) =>
  REPORT.changes.filter((one) => one.part === part).map((one) => one.sentence)

const SAID = [
  {
    language: 'pt',
    report: 'Relatório semanal',
    week: 'A semana de 30 de nov. – 6 de dez. de 2026.',
    load: 'Carga',
    planned: 'Planejado e feito',
    sessions: [
      'ter., 1 de dez., 06:30 Short intervalsTreino-chave Feito como planejadoA atividade de terça-feira, 1 de dez.: 1 h 1 min de 1 h no plano (101,7%); carga 72,0 de 70,0 no plano (102,9%).',
      'qua., 2 de dez., 18:00 Endurance on the trainer Feito como planejadoA atividade de quarta-feira, 2 de dez.: 59 min de 1 h no plano (98,3%); carga 52,0 de 50,0 no plano (104%).',
      'qui., 3 de dez., 06:30 Long intervalsTreino-chave ParcialA atividade de quinta-feira, 3 de dez.: 45 min de 1 h 15 min no plano (60%); carga 50,0 de 85,0 no plano (58,8%).',
      'sáb., 5 de dez., 09:00 Long ride Acima do planejadoA atividade de domingo, 6 de dez., não no dia para o qual o treino foi planejado: 4 h 30 min de 3 h no plano (150%); carga 216,0 de 135,0 no plano (160%).',
      'dom., 6 de dez., 17:00 Endurance on the trainer Não feito',
    ],
    activity: 'A atividade de terça-feira, 1 de dez.',
    notPlanned: 'Não planejadas',
    unplanned: [
      'sex., 4 de dez. Pedal1 h 10 min, carga 60,0.',
      'sex., 4 de dez. Pedal1 h 10 min.',
      'sex., 4 de dez. Pedalcarga 60,0.',
    ],
    nextWeek: 'Alterações para a próxima semana',
    changes: [
      'A carga da próxima semana parte de 450,0, a carga da semana de 30 de nov. de 2026.',
      'Long intervals: nível 1. Treinos que contam para o próximo nível: 0 de 2.',
      'Short intervals: do nível 2 para o nível 3. Treinos que contam para o próximo nível: 2 de 2.',
      'FTP proposto: 262 W, em vigor 250 W.',
      'Ritmo de limiar proposto: 4:38/km, em vigor 4:45/km.',
      'CSS proposto: 1:39.5/100 m, em vigor 1:44.5/100 m.',
    ],
    settings: 'Ver em Configurações',
    written: 'Escrito em 7 de dez. de 2026, 00:27.',
    writeAgain: 'Escrever de novo agora',
    write: 'Escrever agora',
    writing: 'Escrevendo…',
    loads: [
      'Carga 450,0 de um alvo de 380,0 (118,4%). Acima do alvo.',
      'Carga 450,0 de um alvo de 380,0 (100%). No alvo.',
      'Carga 450,0 de um alvo de 380,0 (80%). Abaixo do alvo.',
      'Carga 450,0 de um alvo de 0,0. Não avaliada: a semana não tinha carga-alvo.',
      'Carga 450,0. Não avaliada: a semana não foi gerada.',
      'Carga ainda desconhecida, de um alvo de 380,0. Ainda não avaliada: o histórico de carga não chega até o domingo da semana.',
      'Carga ainda desconhecida. Não avaliada: a semana não foi gerada.',
    ],
    done: [
      'A atividade de terça-feira, 1 de dez.: tempo não registrado; sem carga.',
      'A atividade de terça-feira, 1 de dez.: 1 h 1 min de 1 h no plano (101,7%); carga 72,0 de 0,0 no plano.',
      'A atividade de terça-feira, 1 de dez., não no dia para o qual o treino foi planejado: tempo não registrado; carga 72,0 de 0,0 no plano.',
    ],
    classes: ['Feito', 'Ainda não avaliado', 'Fora do plano'],
  },
  {
    language: 'es',
    report: 'Informe semanal',
    week: 'La semana del 30 nov – 6 dic 2026.',
    load: 'Carga',
    planned: 'Planificado y hecho',
    sessions: [
      `mar, 1 dic, 06:30 Short intervalsSesión clave Hecha según lo planificadoLa actividad del martes, 1 dic: 1 h 1 min de 1 h en el plan (101,7${NBSP}%); carga 72,0 de 70,0 en el plan (102,9${NBSP}%).`,
      `mié, 2 dic, 18:00 Endurance on the trainer Hecha según lo planificadoLa actividad del miércoles, 2 dic: 59 min de 1 h en el plan (98,3${NBSP}%); carga 52,0 de 50,0 en el plan (104${NBSP}%).`,
      `jue, 3 dic, 06:30 Long intervalsSesión clave ParcialLa actividad del jueves, 3 dic: 45 min de 1 h 15 min en el plan (60${NBSP}%); carga 50,0 de 85,0 en el plan (58,8${NBSP}%).`,
      `sáb, 5 dic, 09:00 Long ride Por encima de lo planificadoLa actividad del domingo, 6 dic, no el día para el que estaba planificada la sesión: 4 h 30 min de 3 h en el plan (150${NBSP}%); carga 216,0 de 135,0 en el plan (160${NBSP}%).`,
      'dom, 6 dic, 17:00 Endurance on the trainer No hecha',
    ],
    activity: 'La actividad del martes, 1 dic',
    notPlanned: 'No planificadas',
    unplanned: [
      'vie, 4 dic Bici1 h 10 min, carga 60,0.',
      'vie, 4 dic Bici1 h 10 min.',
      'vie, 4 dic Bicicarga 60,0.',
    ],
    nextWeek: 'Cambios para la próxima semana',
    changes: [
      'La carga de la próxima semana parte de 450,0, la carga de la semana del 30 nov 2026.',
      'Long intervals: nivel 1. Sesiones que cuentan para el próximo nivel: 0 de 2.',
      'Short intervals: del nivel 2 al nivel 3. Sesiones que cuentan para el próximo nivel: 2 de 2.',
      'FTP propuesto: 262 W, vigente 250 W.',
      'Ritmo umbral propuesto: 4:38/km, vigente 4:45/km.',
      'CSS propuesto: 1:39.5/100 m, vigente 1:44.5/100 m.',
    ],
    settings: 'Ver en Configuración',
    written: 'Escrito el 7 dic 2026, 00:27.',
    writeAgain: 'Escribir de nuevo ahora',
    write: 'Escribir ahora',
    writing: 'Escribiendo…',
    loads: [
      `Carga 450,0 de un objetivo de 380,0 (118,4${NBSP}%). Por encima del objetivo.`,
      `Carga 450,0 de un objetivo de 380,0 (100${NBSP}%). Dentro del objetivo.`,
      `Carga 450,0 de un objetivo de 380,0 (80${NBSP}%). Por debajo del objetivo.`,
      'Carga 450,0 de un objetivo de 0,0. Sin evaluar: la semana no tenía carga objetivo.',
      'Carga 450,0. Sin evaluar: la semana no se generó.',
      'Carga aún desconocida, de un objetivo de 380,0. Aún sin evaluar: el historial de carga no llega hasta el domingo de la semana.',
      'Carga aún desconocida. Sin evaluar: la semana no se generó.',
    ],
    done: [
      'La actividad del martes, 1 dic: tiempo no registrado; sin carga.',
      `La actividad del martes, 1 dic: 1 h 1 min de 1 h en el plan (101,7${NBSP}%); carga 72,0 de 0,0 en el plan.`,
      'La actividad del martes, 1 dic, no el día para el que estaba planificada la sesión: tiempo no registrado; carga 72,0 de 0,0 en el plan.',
    ],
    classes: ['Hecha', 'Aún sin evaluar', 'Fuera del plan'],
  },
] as const

/** The loads of `loads` above, in the same order. */
const LOADS: Partial<ReportLoad>[] = [
  {},
  { ratio: 1, verdict: 'within' },
  { ratio: 0.8, verdict: 'below' },
  { target: 0, ratio: null, verdict: null, unjudged: 'no_target' },
  { target: null, ratio: null, verdict: null, unjudged: 'not_generated' },
  { done: null, ratio: null, verdict: null, unjudged: 'series_short' },
  {
    target: null,
    done: null,
    ratio: null,
    verdict: null,
    unjudged: 'not_generated',
  },
]

/** What was done of the session of `done` above, in the same order. */
const DONE: Partial<ReportCarried>[] = [
  { seconds: null, time_ratio: null, load: null, load_ratio: null },
  { load_ratio: null },
  { adjacent: true, seconds: null, time_ratio: null, load_ratio: null },
]

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

const textsOf = (list: HTMLElement) =>
  Array.from(list.children).map((one) => one.textContent)

describe.each(SAID)('the weekly report in $language', (said) => {
  async function open(
    planning: AdaptationPlanning = adaptationPlanningExample,
    routes: Record<string, Handler> = {},
  ) {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      'GET /api/v1/plan': json({ ...planExample, plan: null }),
      [REPORT_READ]: json(planning),
      'GET /api/v1/publish/status': json(publishStatusExample),
      ...nothingToOfferRoutes,
      ...routes,
    })
    renderApp('/planning')
    const block = await screen.findByRole('region', { name: said.report })
    await within(block).findByRole('button')
    return block
  }

  const reporting = (changes: Partial<AdaptationReport>) =>
    open({
      ...adaptationPlanningExample,
      report: { ...REPORT, ...changes },
    })

  const loadLine = (block: HTMLElement) =>
    within(block).getByText(said.load).parentElement!.textContent

  it('says the week, each session, and the changes for the next with the server’s sentences', async () => {
    const block = await reporting({
      unplanned: [
        UNPLANNED!,
        { ...UNPLANNED!, id: 'made-up-1', load: null },
        { ...UNPLANNED!, id: 'made-up-2', seconds: null },
      ],
    })

    expect(within(block).getByText(said.week)).toBeInTheDocument()
    expect(within(block).getByText(said.planned)).toBeInTheDocument()
    expect(
      within(block)
        .getAllByRole('heading', { level: 3 })
        .map((one) => one.textContent),
    ).toEqual([said.notPlanned, said.nextWeek])
    const [sessions, unplanned, changes] = within(block).getAllByRole('list')
    expect(textsOf(sessions!)).toEqual(said.sessions)
    expect(
      within(sessions!).getByRole('link', { name: said.activity }),
    ).toHaveAttribute('href', `/calendar/activity/${SESSION!.done!.id}`)
    expect(textsOf(unplanned!)).toEqual(said.unplanned)

    const sentences = [
      ...sentenceOf('basis'),
      ...sentenceOf('template'),
      ...(['proposal', 'run_proposal', 'swim_proposal'] as const).map(
        (part) => `${sentenceOf(part)[0]} ${said.settings}.`,
      ),
    ]
    expect(textsOf(changes!)).toEqual(
      said.changes.map((one, index) => `${one} ${sentences[index]}`),
    )
    const links = within(changes!).getAllByRole('link', {
      name: said.settings,
    })
    expect(links).toHaveLength(3)
    expect(links[0]).toHaveAttribute('href', '/settings#thresholds')

    expect(within(block).getByText(said.written)).toBeInTheDocument()
    expect(
      within(block).getByRole('button', { name: said.writeAgain }),
    ).toBeEnabled()
  })

  it.each(LOADS.map((load, index) => ({ load, line: said.loads[index]! })))(
    'says $line',
    async ({ load, line }) => {
      const block = await reporting({ load: { ...REPORT.load, ...load } })

      expect(loadLine(block)).toBe(line)
    },
  )

  it('says what was not recorded, and a load with none planned', async () => {
    const block = await reporting({
      sessions: DONE.map((done, index) => ({
        ...SESSION!,
        id: `made-up-${index}`,
        load: 0,
        done: { ...SESSION!.done!, ...done },
      })),
    })

    const [sessions] = within(block).getAllByRole('list')
    expect(
      Array.from(sessions!.children).map(
        (one) => one.lastElementChild!.textContent,
      ),
    ).toEqual(said.done)
  })

  it('says a session with no class, and one of no plan', async () => {
    const block = await reporting({
      sessions: [
        { ...SESSION!, id: 'made-up-1', kind: null },
        { ...SESSION!, id: 'made-up-2', kind: null, done: null },
        { ...SESSION!, id: 'made-up-3', kind: 'unplanned', done: null },
      ],
    })

    const [sessions] = within(block).getAllByRole('list')
    expect(
      Array.from(sessions!.children).map(
        (one) => one.querySelector('strong')!.textContent,
      ),
    ).toEqual(said.classes)
  })

  it('offers to write a report not written yet, and says that it is being written', async () => {
    const user = userEvent.setup()
    let answer = (_response: Response) => {}
    const block = await open(
      {
        ...noReport,
        nothing: { case: 'not_written', sentence: 'Made-up sentence.' },
      },
      {
        [REPORT_RUN]: () =>
          new Promise<Response>((resolve) => {
            answer = resolve
          }),
      },
    )

    const button = within(block).getByRole('button', { name: said.write })
    await user.click(button)
    expect(button).toHaveTextContent(said.writing)
    expect(button).toBeDisabled()
    answer(Response.json({ detail: 'Made-up refusal' }, { status: 409 }))
    expect(await within(block).findByRole('alert')).toHaveTextContent(
      /^Made-up refusal\.$/,
    )
    expect(button).toHaveTextContent(said.write)
  })
})
