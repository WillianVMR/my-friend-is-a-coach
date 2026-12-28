import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  ChangeEntry,
  ChangeKind,
  HistorySession,
  Plan,
  PlannedWeek,
  WeekHistory,
} from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import {
  changesExample,
  commandsAppliedExample,
  commandsOptionsExample,
  commandsPreviewExample,
  planExample,
  publishStatusExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { noReportRoutes } from '../../test/report'
import { LANGUAGES } from '../../words/language'
import { changeWords } from './changeWords'
import { changeKindWords, historyWords } from './historyWords'

/**
 * The History of a week in Portuguese and Spanish. The week is the one of the
 * commands' examples, of 18 to 24 January 2027; its history is the example of
 * GET /changes, or made of its changes. Titles, reasons and refusals are as
 * the stubbed server sends them, in English. Instants are in UTC, the tests'
 * time zone.
 */

const RIDE = 'Endurance ride indoors'

const SAID = [
  {
    language: 'pt',
    week: 'Semana de 18 de jan. de 2027 a 24 de jan. de 2027',
    history: 'Histórico',
    generated: [
      'Gerada em 5 de mar. de 2027, 18:00.',
      'Gerada em 4 de mar. de 2027, 19:30, substituída depois.',
    ],
    nothing: 'Nada foi alterado nesta semana.',
    changes: 'Alterações',
    briefBy: {
      coach: 'Feita com as orientações do treinador.',
      athlete: 'Feita com suas orientações.',
    },
    why: 'Motivo:',
    revertOf: 'Reversão da alteração de 6 de mar. de 2027, 09:20',
    moved: 'Movido Alteração revertida',
    twoKinds: 'Movido, Pulado',
    coach: 'Alteração redigida pelo treinador.',
    engine: 'Alteração proposta pelas regras.',
    undo: ['Desfazer', 'Desfazer a alteração de 10 de mar. de 2027, 12:40'],
    revert: ['Reverter', 'Reverter a alteração de 6 de mar. de 2027, 09:10'],
    previewing: 'Pré-visualizando…',
    preview: 'O que esta alteração muda',
    later:
      'Uma alteração posterior também alterou estes treinos. Reverter esta alteração os deixa como eram antes dela, por isso a alteração posterior feita neles também se perde.',
    sessions: 'Treinos',
    sides: [
      `Antes${RIDE}quinta-feira, 11 de mar.17:301 hCarga 42,9`,
      `Depois${RIDE}Alterado à mãoTravadosexta-feira, 12 de mar.19:301 hCarga 42,9`,
    ],
    notThere: 'AntesNão existia',
    deleted: 'DepoisExcluído',
  },
  {
    language: 'es',
    week: 'Semana del 18 ene 2027 al 24 ene 2027',
    history: 'Historial',
    generated: [
      'Generada el 5 mar 2027, 18:00.',
      'Generada el 4 mar 2027, 19:30, reemplazada después.',
    ],
    nothing: 'No se modificó nada en esta semana.',
    changes: 'Cambios',
    briefBy: {
      coach: 'Hecha con las indicaciones del entrenador.',
      athlete: 'Hecha con tus indicaciones.',
    },
    why: 'Motivo:',
    revertOf: 'Reversión del cambio del 6 mar 2027, 09:20',
    moved: 'Movida Cambio revertido',
    twoKinds: 'Movida, Omitida',
    coach: 'Cambio redactado por el entrenador.',
    engine: 'Cambio propuesto por las reglas.',
    undo: ['Deshacer', 'Deshacer el cambio del 10 mar 2027, 12:40'],
    revert: ['Revertir', 'Revertir el cambio del 6 mar 2027, 09:10'],
    previewing: 'Previsualizando…',
    preview: 'Lo que modifica este cambio',
    later:
      'Un cambio posterior también modificó estas sesiones. Revertir este cambio las deja como estaban antes de él, por eso el cambio posterior hecho en ellas también se pierde.',
    sessions: 'Sesiones',
    sides: [
      `Antes${RIDE}jueves, 11 mar17:301 hCarga 42,9`,
      `Después${RIDE}Modificada a manoBloqueadaviernes, 12 mar19:301 hCarga 42,9`,
    ],
    notThere: 'AntesNo existía',
    deleted: 'DespuésEliminada',
  },
] as const

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

const PLAN: Plan = {
  ...planExample,
  today: '2027-01-20',
  next: {
    week_start: '2027-01-18',
    week_end: '2027-01-24',
    planned: true,
    edited: false,
  },
  plan: { ...planExample.plan!, week_start: '2027-01-18', is_next: true },
}

const WEEK: PlannedWeek = {
  ...commandsAppliedExample.week,
  sessions: commandsPreviewExample.before.sessions.map(
    ({ changed: _changed, ...one }) => ({ ...one, id: one.id! }),
  ),
  edited: false,
  warnings: [],
}

const CURRENT = changesExample.plans[0]!
/** The example's changes: a revert, one the rules proposed, a skip, a move since reverted, a session added. */
const [REVERT, RULES, , MOVE, ADD] = CURRENT.changes as [
  ChangeEntry,
  ChangeEntry,
  ChangeEntry,
  ChangeEntry,
  ChangeEntry,
]

const withChanges = (
  changes: ChangeEntry[],
  plan: Partial<WeekHistory['plans'][number]> = {},
): WeekHistory => ({
  ...changesExample,
  plans: [{ ...CURRENT, ...plan, changes }],
})

const deletedOf = (one: HistorySession): HistorySession => ({
  ...one,
  deleted: true,
})

describe.each(SAID)('the history of a week in $language', (said) => {
  async function openHistory({
    history = changesExample,
    preview = json(commandsPreviewExample),
  }: { history?: WeekHistory; preview?: Handler } = {}) {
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
      'GET /api/v1/changes?week_start=2027-01-18': json(history),
      'POST /api/v1/commands/preview': preview,
    })
    const user = userEvent.setup()
    renderApp('/planning')
    const region = await screen.findByRole('region', { name: said.week })
    await user.click(within(region).getByRole('button', { name: said.history }))
    const part = within(region).getByRole('group', { name: said.history })
    return { user, region, part }
  }

  /** The changes shown, in order. */
  const entries = async (part: HTMLElement, name: string) =>
    Array.from((await within(part).findByRole('list', { name })).children).map(
      (one) => one as HTMLElement,
    )

  it('says when each plan was made and with whose brief, and what each change did', async () => {
    const { part } = await openHistory()

    const [revert, rules, , move, add] = await entries(part, said.generated[0])
    expect(
      within(part)
        .getAllByRole('heading', { level: 3 })
        .map((one) => one.textContent),
    ).toEqual(said.generated)
    expect(within(part).getByText(said.briefBy.coach)).toBeInTheDocument()
    expect(
      within(part).getAllByText(said.why)[0]!.parentElement,
    ).toHaveTextContent(`${said.why} ${CURRENT.brief_why}`)

    expect(within(revert!).getByText(said.revertOf)).toBeInTheDocument()
    expect(within(rules!).getByText(said.engine)).toBeInTheDocument()
    expect(within(rules!).getByText(said.why).parentElement).toHaveTextContent(
      `${said.why} ${RULES.why}`,
    )
    expect(within(rules!).getByText(`${RULES.refused}.`)).toBeInTheDocument()
    expect(move!.children[1]).toHaveTextContent(said.moved)
    const sessions = within(move!).getByRole('list', { name: said.sessions })
    expect(
      Array.from(sessions.children[0]!.children).map((one) => one.textContent),
    ).toEqual(said.sides)
    expect(
      within(add!).getByRole('list', { name: said.sessions }).children[0]!
        .children[0],
    ).toHaveTextContent(said.notThere)

    // The plan before it: the coach's sessions, one of them deleted.
    const [, used] = await entries(part, said.generated[1])
    expect(within(used!).getByText(said.coach)).toBeInTheDocument()
    expect(
      within(used!).getByRole('list', { name: said.sessions }).children[0]!
        .children[1],
    ).toHaveTextContent(said.deleted)
  })

  it('says that nothing was changed, and a plan made with the athlete’s brief', async () => {
    const { part } = await openHistory({
      history: withChanges([], { brief_by: 'athlete', brief_why: null }),
    })

    expect(await within(part).findByText(said.nothing)).toBeInTheDocument()
    expect(within(part).getByText(said.briefBy.athlete)).toBeInTheDocument()
    expect(within(part).queryByText(said.why)).toBeNull()
  })

  it('says the two kinds of a change, each once, in a list with a name of its own', async () => {
    const { part } = await openHistory({
      history: withChanges([
        {
          ...MOVE,
          reverted: false,
          kinds: ['move_session', 'skip_session', 'move_session'],
        },
      ]),
    })

    const [both] = await entries(part, said.changes)
    expect(both!.children[1]!.textContent).toBe(said.twoKinds)
  })

  it('offers Undo on the newest change and Revert on an older one, which says what a later change loses', async () => {
    let answer = (_response: Response) => {}
    const { user, region, part } = await openHistory({
      history: withChanges([REVERT, { ...ADD, changed_later: true }]),
      preview: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })
    await entries(part, said.changes)

    const buttons = within(part).getAllByRole('button')
    expect(
      buttons.map((one) => [one.textContent, one.getAttribute('aria-label')]),
    ).toEqual([said.undo, said.revert])
    const [, revert] = buttons
    expect(within(part).getByText(said.later)).toBeInTheDocument()
    await waitFor(() => expect(revert).toBeEnabled())
    expect(revert).toHaveAccessibleDescription(said.later)

    await user.click(revert!)
    expect(revert).toHaveTextContent(said.previewing)
    answer(Response.json(commandsPreviewExample))
    expect(
      await within(region).findByRole('region', { name: said.preview }),
    ).toBeInTheDocument()
  })

  it('closes the week’s refusal, and that of a preview, with a full stop', async () => {
    const { user, part } = await openHistory({
      history: { ...withChanges([REVERT]), refused: 'Made-up refusal' },
      preview: () =>
        Response.json({ detail: 'Another made-up refusal' }, { status: 422 }),
    })

    expect(await within(part).findByText('Made-up refusal.')).toBeVisible()
    const undo = within(part).getByRole('button', { name: said.undo[1] })
    await waitFor(() => expect(undo).toBeEnabled())
    await user.click(undo)
    expect(await within(part).findByRole('alert')).toHaveTextContent(
      /^Another made-up refusal\.$/,
    )
  })

  it('says a session that a change deleted', async () => {
    const [one] = MOVE.sessions
    const { part } = await openHistory({
      history: withChanges([
        {
          ...MOVE,
          kinds: ['delete_session'],
          sessions: [{ before: one!.before, after: deletedOf(one!.after) }],
        },
      ]),
    })

    const [entry] = await entries(part, said.changes)
    expect(
      within(entry!).getByRole('list', { name: said.sessions }).children[0]!
        .children[1],
    ).toHaveTextContent(said.deleted)
  })
})

const KINDS = {
  pt: {
    move_session: 'Movido',
    swap_sessions: 'Trocado',
    replace_session: 'Substituído',
    resize_session: 'Duração alterada',
    change_level: 'Nível alterado',
    skip_session: 'Pulado',
    delete_session: 'Excluído',
    lock_session: 'Travado',
    unlock_session: 'Destravado',
    add_session: 'Adicionado',
    regenerate_week: 'Semana refeita',
    apply_threshold: 'Limiares aplicados',
    write_sessions: 'Treinos do treinador aplicados',
  },
  es: {
    move_session: 'Movida',
    swap_sessions: 'Intercambiada',
    replace_session: 'Reemplazada',
    resize_session: 'Duración modificada',
    change_level: 'Nivel modificado',
    skip_session: 'Omitida',
    delete_session: 'Eliminada',
    lock_session: 'Bloqueada',
    unlock_session: 'Desbloqueada',
    add_session: 'Añadida',
    regenerate_week: 'Semana rehecha',
    apply_threshold: 'Umbrales aplicados',
    write_sessions: 'Sesiones del entrenador aplicadas',
  },
} satisfies Record<string, Record<Exclude<ChangeKind, 'revert_change'>, string>>

it.each(['pt', 'es'] as const)('names every kind of change in %s', (one) => {
  expect(changeKindWords[one]).toEqual(KINDS[one])
})

// A change says a word once: two kinds that read alike would be one.
it.each(LANGUAGES)('says no two kinds of change alike in %s', (language) => {
  const kinds = Object.values<string>(changeKindWords[language])
  expect(new Set(kinds).size).toBe(kinds.length)
  const { before, notThere, deleted } = historyWords[language]
  const sides = [before, changeWords[language].after, notThere, deleted]
  expect(new Set(sides).size).toBe(sides.length)
})
