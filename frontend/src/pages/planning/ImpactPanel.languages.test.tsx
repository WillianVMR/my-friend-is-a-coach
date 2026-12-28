import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  CommandsPreview,
  Plan,
  PlannedWeek,
  PreviewSide,
  SportShare,
  WeekAdaptation,
} from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import {
  adaptationWeekPreviewExample,
  adaptationWeekPreviewNothingExample,
  commandsAppliedExample,
  commandsOptionsExample,
  commandsPreviewExample,
  planExample,
  publishStatusExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { noReportRoutes } from '../../test/report'

/**
 * The preview of a change to a week, and Adapt the rest of this week, in
 * Portuguese and Spanish. The week is the one of the commands' examples, of 18
 * to 24 January 2027. Titles and the server's sentences are as the stubbed
 * server sends them, in English; every number is made up.
 */

const RIDE = 'Endurance ride indoors'

const SAID = [
  {
    language: 'pt',
    week: 'Semana de 18 de jan. de 2027 a 24 de jan. de 2027',
    change: `Alterar: ${RIDE}, na quarta-feira às 17:30`,
    skip: 'Pular',
    whatChanges: 'O que esta alteração muda',
    sessions: 'Treinos',
    none: 'Nenhum.',
    now: 'Agora',
    after: 'Depois',
    before: [`${RIDE}quarta-feira, 20 de jan.17:301 hCarga 42,9`],
    changed: [
      `${RIDE}Alterado à mãoTravadosexta-feira, 22 de jan.17:1545 minCarga 32,2`,
      `${RIDE}Alterado à mãoTravadoQuebra uma regrasexta-feira, 22 de jan.20:301 hCarga 42,9`,
    ],
    weekTable: 'A semana agora e depois da alteração',
    rows: [
      ['Carga', '242,1', '274,3'],
      ['Tempo', '5 h 5 min', '5 h 50 min'],
      ['Bike', '4 h 0 min, 80% do tempo', '5 h 0 min, 100% do tempo'],
      ['Corrida', '1 h 0 min, 20% do tempo', '–'],
      ['Condicionamento no domingo', '41,5', '42,3'],
      ['Fadiga no domingo', '52,3', '55,5'],
      ['Forma no domingo', '−10,8', '−13,3'],
    ],
    zones: 'Tempo nas zonas',
    low: 'Baixa 92,1%',
    noTime: 'Nenhum tempo planejado.',
    apply: 'Aplicar',
    applying: 'Aplicando…',
    cancel: 'Cancelar',
    previewAgain: 'Pré-visualizar de novo',
    applied: 'Alteração aplicada.',
    makeAgain: ['Refazer', 'Refazer esta semana'],
    applyThresholds: ['Aplicar os limiares', 'Aplicar os limiares em vigor'],
    thresholdsTable: 'Os limiares agora e depois da alteração',
    thresholds: [
      ['FTP da bike', '250 W', '262 W'],
      ['LTHR da bike', '160 bpm', '161 bpm'],
      ['Ritmo de limiar da corrida', '4:30/km', '–'],
      ['CSS da natação', '–', '1:38/100 m'],
      ['LTHR da corrida', '165 bpm', '166 bpm'],
    ],
    adapt: 'Adaptar o resto desta semana',
    found: 'O que foi encontrado',
    of: ['terça-feira, 19 de jan.', 'segunda-feira, 18 de jan.'],
    why: 'Motivo:',
    close: 'Fechar',
  },
  {
    language: 'es',
    week: 'Semana del 18 ene 2027 al 24 ene 2027',
    change: `Modificar: ${RIDE}, el miércoles a las 17:30`,
    skip: 'Omitir',
    whatChanges: 'Lo que modifica este cambio',
    sessions: 'Sesiones',
    none: 'Ninguna.',
    now: 'Ahora',
    after: 'Después',
    before: [`${RIDE}miércoles, 20 ene17:301 hCarga 42,9`],
    changed: [
      `${RIDE}Modificada a manoBloqueadaviernes, 22 ene17:1545 minCarga 32,2`,
      `${RIDE}Modificada a manoBloqueadaIncumple una reglaviernes, 22 ene20:301 hCarga 42,9`,
    ],
    weekTable: 'La semana ahora y después del cambio',
    rows: [
      ['Carga', '242,1', '274,3'],
      ['Tiempo', '5 h 5 min', '5 h 50 min'],
      ['Bici', '4 h 0 min, 80 % del tiempo', '5 h 0 min, 100 % del tiempo'],
      ['Carrera', '1 h 0 min, 20 % del tiempo', '–'],
      ['Condición física el domingo', '41,5', '42,3'],
      ['Fatiga el domingo', '52,3', '55,5'],
      ['Forma el domingo', '−10,8', '−13,3'],
    ],
    zones: 'Tiempo en las zonas',
    low: 'Baja 92,1 %',
    noTime: 'Ningún tiempo planificado.',
    apply: 'Aplicar',
    applying: 'Aplicando…',
    cancel: 'Cancelar',
    previewAgain: 'Previsualizar de nuevo',
    applied: 'Cambio aplicado.',
    makeAgain: ['Rehacer', 'Rehacer esta semana'],
    applyThresholds: ['Aplicar los umbrales', 'Aplicar los umbrales vigentes'],
    thresholdsTable: 'Los umbrales ahora y después del cambio',
    thresholds: [
      ['FTP de la bici', '250 W', '262 W'],
      ['LTHR de la bici', '160 bpm', '161 bpm'],
      ['Ritmo umbral de la carrera a pie', '4:30/km', '–'],
      ['CSS de la natación', '–', '1:38/100 m'],
      ['LTHR de la carrera a pie', '165 bpm', '166 bpm'],
    ],
    adapt: 'Adaptar el resto de esta semana',
    found: 'Lo que se encontró',
    of: ['martes, 19 ene', 'lunes, 18 ene'],
    why: 'Motivo:',
    close: 'Cerrar',
  },
] as const

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

/** What an element says, its spaces told as one: Spanish puts a hard one before a percent sign. */
const text = (element: Element) =>
  (element.textContent ?? '').replace(/\s+/g, ' ')

/** Made with thresholds that no longer hold, so that they can be applied. */
const PLAN: Plan = {
  ...planExample,
  today: '2027-01-20',
  next: {
    week_start: '2027-01-18',
    week_end: '2027-01-24',
    planned: true,
    edited: false,
  },
  plan: {
    ...planExample.plan!,
    week_start: '2027-01-18',
    is_next: true,
    made_from: { ...planExample.plan!.made_from, thresholds_changed: true },
  },
}

const WEEK: PlannedWeek = {
  ...commandsAppliedExample.week,
  sessions: commandsPreviewExample.before.sessions.map(
    ({ changed: _changed, ...one }) => ({ ...one, id: one.id! }),
  ),
  edited: false,
  warnings: [],
}

const sum = (
  sport: SportShare['sport'],
  seconds: number,
  share: number,
): SportShare => ({ sport, seconds, load: 50, share })

const previewed = (
  before: Partial<PreviewSide>,
  after: Partial<PreviewSide>,
): CommandsPreview => ({
  ...commandsPreviewExample,
  before: { ...commandsPreviewExample.before, ...before },
  after: { ...commandsPreviewExample.after, ...after },
})

describe.each(SAID)('a change previewed, in $language', (said) => {
  async function openWeek(routes: Record<string, Handler> = {}) {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      ...noReportRoutes,
      'GET /api/v1/plan': json(PLAN),
      'GET /api/v1/plan/weeks?from=2027-01-20&to=2027-01-24': json({
        weeks: [WEEK],
      }),
      'GET /api/v1/commands/options?week_start=2027-01-18': json(
        commandsOptionsExample,
      ),
      'GET /api/v1/publish/status': json(publishStatusExample),
      'POST /api/v1/commands/preview': json(commandsPreviewExample),
      ...routes,
    })
    renderApp('/planning')
    const region = within(
      await screen.findByRole('region', { name: said.week }),
    )
    await region.findByRole('button', { name: said.change })
    return { user: userEvent.setup(), region }
  }

  /** Skip Wednesday's ride, whose preview the stub answers. */
  async function openPreview(routes: Record<string, Handler> = {}) {
    const { user, region } = await openWeek(routes)
    await user.click(region.getByRole('button', { name: said.change }))
    await user.click(region.getByRole('button', { name: said.skip }))
    const panel = within(
      await region.findByRole('region', { name: said.whatChanges }),
    )
    return { user, region, panel }
  }

  type Queries = ReturnType<typeof within>

  const lines = (panel: Queries, side: string) =>
    within(
      within(panel.getByRole('group', { name: said.sessions })).getByRole(
        'list',
        { name: side },
      ),
    )
      .getAllByRole('listitem')
      .map(text)

  const table = (panel: Queries, name: string) => {
    const [head, ...rows] = within(
      panel.getByRole('table', { name }),
    ).getAllByRole('row')
    expect(
      within(head!)
        .getAllByRole('columnheader')
        .map((one) => one.textContent),
    ).toEqual([said.now, said.after])
    return rows.map((row) => Array.from(row.children).map(text))
  }

  it('says its sessions, its figures and its zones, now and after', async () => {
    const { panel } = await openPreview({
      'POST /api/v1/commands/preview': json(
        previewed(
          { by_sport: [sum('bike', 14_400, 0.8), sum('run', 3_600, 0.2)] },
          { by_sport: [sum('bike', 18_000, 1)] },
        ),
      ),
    })

    expect(lines(panel, said.now)).toEqual(said.before)
    expect(lines(panel, said.after)).toEqual(said.changed)
    expect(table(panel, said.weekTable)).toEqual(said.rows)
    const zones = within(panel.getByRole('group', { name: said.zones }))
    expect(text(zones.getByRole('group', { name: said.now }))).toContain(
      said.low,
    )
    expect(zones.getByRole('group', { name: said.after })).toBeInTheDocument()
  })

  it('says that nothing is left of a side with no session and no planned time', async () => {
    const { panel } = await openPreview({
      'POST /api/v1/commands/preview': json(
        previewed({}, { sessions: [], intensity: null }),
      ),
    })

    expect(
      within(panel.getByRole('group', { name: said.sessions })).getByText(
        said.none,
      ),
    ).toBeInTheDocument()
    expect(
      within(panel.getByRole('group', { name: said.zones })).getByText(
        said.noTime,
      ).previousElementSibling,
    ).toHaveTextContent(said.after)
  })

  it('is applied, and said to be', async () => {
    let answer = (_response: Response) => {}
    const { user, region, panel } = await openPreview({
      'POST /api/v1/commands/apply': () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })
    await user.click(panel.getByRole('button', { name: said.apply }))

    expect(panel.getByRole('button', { name: said.applying })).toBeDisabled()
    expect(region.queryByText(said.applied)).toBeNull()
    answer(Response.json(commandsAppliedExample))
    expect(await region.findByText(said.applied)).toHaveAttribute(
      'role',
      'status',
    )
  })

  it('is previewed again when the server refuses it, or cancelled', async () => {
    const { user, region, panel } = await openPreview({
      'POST /api/v1/commands/apply': () =>
        Response.json({ detail: 'Made-up refusal.' }, { status: 409 }),
    })
    await user.click(panel.getByRole('button', { name: said.apply }))

    expect(await panel.findByRole('alert')).toHaveTextContent(
      'Made-up refusal.',
    )
    expect(
      panel.getByRole('button', { name: said.previewAgain }),
    ).toBeInTheDocument()
    await waitFor(() =>
      expect(panel.getByRole('button', { name: said.cancel })).toBeEnabled(),
    )
    await user.click(panel.getByRole('button', { name: said.cancel }))
    expect(region.queryByRole('region', { name: said.whatChanges })).toBeNull()
  })

  it('is headed as a week made again', async () => {
    const { user, region } = await openWeek()
    const [button, heading] = said.makeAgain
    await user.click(region.getByRole('button', { name: button }))

    expect(
      await region.findByRole('region', { name: heading }),
    ).toBeInTheDocument()
  })

  it('says the thresholds before and after when they are applied', async () => {
    const { user, region } = await openWeek({
      'POST /api/v1/commands/preview': json({
        ...commandsPreviewExample,
        thresholds: {
          before: {
            ftp: 250,
            lthr: 160,
            threshold_pace: 270,
            css: null,
            run_lthr: 165,
          },
          after: {
            ftp: 262,
            lthr: 161,
            threshold_pace: null,
            css: 98,
            run_lthr: 166,
          },
        },
      } satisfies CommandsPreview),
    })
    const [button, heading] = said.applyThresholds
    await user.click(region.getByRole('button', { name: button }))

    const panel = within(await region.findByRole('region', { name: heading }))
    expect(table(panel, said.thresholdsTable)).toEqual(said.thresholds)
  })

  async function openAdapt(answer: WeekAdaptation) {
    const { user, region } = await openWeek({
      'POST /api/v1/adaptation/week/preview': json(answer),
    })
    await user.click(region.getByRole('button', { name: said.adapt }))
    const panel = await region.findByRole('region', { name: said.adapt })
    return { user, panel: within(panel) }
  }

  it('says what adapting the week found, by its day and title in bold, and why the change', async () => {
    const { panel } = await openAdapt(adaptationWeekPreviewExample)

    const found = within(panel.getByRole('group', { name: said.found }))
    const [red, missed] = found.getAllByRole('listitem')
    expect(text(red!)).toBe(
      `${said.of[0]}, Long intervals: Readiness is red and this is the next key session.`,
    )
    expect(text(missed!)).toBe(
      `${said.of[1]}, Short intervals: This key session was not done.`,
    )
    expect(text(red!.firstElementChild!)).toBe(
      `${said.of[0]}, Long intervals: `,
    )
    expect(text(panel.getByText(said.why).closest('p')!)).toBe(
      `${said.why} ${adaptationWeekPreviewExample.proposal!.sentence}`,
    )
    expect(panel.getByRole('button', { name: said.apply })).toBeInTheDocument()
  })

  it('closes when there is nothing to adapt', async () => {
    const { user, panel } = await openAdapt(adaptationWeekPreviewNothingExample)

    await user.click(panel.getByRole('button', { name: said.close }))
    expect(screen.queryByRole('region', { name: said.adapt })).toBeNull()
  })
})
