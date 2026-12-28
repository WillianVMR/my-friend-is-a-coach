import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  CommandsPreview,
  EditViolation,
  Plan,
  PlannedWeek,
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
import { violationWords } from './violationWords'

/**
 * The rules broken in the preview of a change and in the history of a week, in
 * Portuguese and Spanish. A rule's sentence is as the stubbed server sends it,
 * in English. The rules of a week as it stands are in
 * `WeekSection.languages.test.tsx`, the rest of the history in
 * `HistoryPart.languages.test.tsx`.
 */

const OUTSIDE = "This session does not lie inside one of the day's windows."

const SAID = [
  {
    language: 'pt',
    week: 'Semana de 18 de jan. de 2027 a 24 de jan. de 2027',
    change: /^Alterar: /,
    skip: 'Pular',
    preview: 'O que esta alteração muda',
    sessions: 'Treinos',
    noSessions: 'Nenhum.',
    apply: 'Aplicar',
    after: 'Regras quebradas depois da alteração',
    now: 'Regras quebradas agora',
    canApply:
      'Uma regra quebrada é um aviso. Você pode aplicar a alteração mesmo assim.',
    broken: [
      `Nova sexta-feira, 22 de jan., 20:30: ${OUTSIDE}`,
      `sábado, 23 de jan.: ${OUTSIDE}`,
    ],
    new: 'Nova',
    none: 'Nenhuma.',
    history: 'Histórico',
    inHistory: 'Regras quebradas depois desta alteração',
    changed: `sexta-feira, 12 de mar., 19:30: ${OUTSIDE}`,
  },
  {
    language: 'es',
    week: 'Semana del 18 ene 2027 al 24 ene 2027',
    change: /^Modificar: /,
    skip: 'Omitir',
    preview: 'Lo que modifica este cambio',
    sessions: 'Sesiones',
    noSessions: 'Ninguna.',
    apply: 'Aplicar',
    after: 'Reglas incumplidas después del cambio',
    now: 'Reglas incumplidas ahora',
    canApply:
      'Una regla incumplida es un aviso. Puedes aplicar el cambio de todos modos.',
    broken: [
      `Nueva viernes, 22 ene, 20:30: ${OUTSIDE}`,
      `sábado, 23 ene: ${OUTSIDE}`,
    ],
    new: 'Nueva',
    none: 'Ninguna.',
    history: 'Historial',
    inHistory: 'Reglas incumplidas después de este cambio',
    changed: `viernes, 12 mar, 19:30: ${OUTSIDE}`,
  },
] as const

const json = (body: unknown) => () => Response.json(body)

/** The week of the commands' examples, generated, today its Wednesday. */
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

const [NEW_RULE] = commandsPreviewExample.after.violations

const previewed = (
  before: EditViolation[],
  after: EditViolation[],
): CommandsPreview => ({
  ...commandsPreviewExample,
  before: { ...commandsPreviewExample.before, violations: before },
  after: { ...commandsPreviewExample.after, violations: after },
})

describe.each(SAID)('the rules broken, in $language', (said) => {
  async function openWeek(preview: CommandsPreview = commandsPreviewExample) {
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
      'GET /api/v1/changes?week_start=2027-01-18': json(changesExample),
      'POST /api/v1/commands/preview': json(preview),
    })
    renderApp('/planning')
    return await screen.findByRole('region', { name: said.week })
  }

  /** Skip a session of the week and read the preview. */
  async function openPreview(preview: CommandsPreview) {
    const user = userEvent.setup()
    const region = within(await openWeek(preview))
    const [change] = await region.findAllByRole('button', {
      name: said.change,
    })
    await user.click(change!)
    await user.click(region.getByRole('button', { name: said.skip }))
    return within(await region.findByRole('region', { name: said.preview }))
  }

  const lines = (list: HTMLElement) =>
    Array.from(list.children).map((one) => one.textContent)

  it('says those after a change previewed, the new one marked, and those now', async () => {
    const old = { ...NEW_RULE!, day: '2027-01-23', start: null, new: false }
    const panel = await openPreview(previewed([old], [NEW_RULE!, old]))

    const after = panel.getByRole('list', { name: said.after })
    expect(lines(after)).toEqual(said.broken)
    expect(within(after).getAllByText(said.new)).toHaveLength(1)
    expect(lines(panel.getByRole('list', { name: said.now }))).toEqual([
      said.broken[1],
    ])
    expect(panel.getByText(said.canApply)).toBeInTheDocument()
    expect(
      panel.getByRole('group', { name: said.sessions }),
    ).toBeInTheDocument()
    expect(panel.getByRole('button', { name: said.apply })).toBeInTheDocument()
  })

  it('says there is none after a change, which is not the "None." of its sessions', async () => {
    const none = previewed([], [])
    const panel = await openPreview({
      ...none,
      after: { ...none.after, sessions: [] },
    })

    expect(
      panel.getByRole('heading', { level: 4, name: said.after })
        .nextElementSibling,
    ).toHaveTextContent(said.none)
    expect(panel.queryByRole('heading', { name: said.now })).toBeNull()
    expect(
      within(panel.getByRole('group', { name: said.sessions })).getByText(
        said.noSessions,
      ),
    ).toBeInTheDocument()
  })

  it('says those after a change in the history', async () => {
    const user = userEvent.setup()
    const region = within(await openWeek())
    await user.click(region.getByRole('button', { name: said.history }))
    const history = within(region.getByRole('group', { name: said.history }))

    const [rules] = await history.findAllByRole('list', {
      name: said.inHistory,
    })
    expect(lines(rules!)).toEqual([said.changed])
    expect(
      history.getAllByRole('list', { name: said.sessions })[0],
    ).toBeInTheDocument()
  })
})

it.each(LANGUAGES)(
  'names the lists one page can show apart, in %s',
  (language) => {
    const { weekBreaks, afterTheChange, now, afterThisChange } =
      violationWords[language]
    const names = [weekBreaks, afterTheChange, now, afterThisChange]
    expect(new Set(names).size).toBe(names.length)
  },
)
