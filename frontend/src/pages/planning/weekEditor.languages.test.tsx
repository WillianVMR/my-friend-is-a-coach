import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import serverWords from '../../../mock/words.json'
import type { EditOptions, Plan, PlannedWeek } from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import {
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
import { actionWords, editorWords } from './editorWords'

/**
 * The editor of a generated week in Portuguese and Spanish: a session's
 * actions and their forms, a session added, the week made again and removed.
 * The week is the one of the commands' examples, of 18 to 24 January 2027,
 * today the Wednesday. Titles, a template's name and the server's refusal are
 * as the stubbed server sends them, in English.
 */

const RIDE = 'Endurance ride indoors'

const SAID = [
  {
    language: 'pt',
    week: 'Semana de 18 de jan. de 2027 a 24 de jan. de 2027',
    session: `${RIDE}, na quarta-feira às 17:30`,
    other: 'Endurance ride outdoors, no sábado às 07:30',
    change: 'Alterar',
    actionsFor: 'Ações do treino',
    actions: [
      'Mover',
      'Trocar com…',
      'Substituir',
      'Alterar a duração',
      'Alterar o nível',
      'Pular',
      'Excluir',
      'Travar',
      'Destravar',
    ],
    askTheCoach: 'Peça ao treinador para alterar este treino.',
    close: 'Fechar',
    preview: 'Pré-visualizar',
    previewing: 'Pré-visualizando…',
    day: ['Dia', 'Escolha um dia', 'quinta-feira, 21 de jan.'],
    start: 'Início',
    noWindow: 'Nenhuma janela nesse dia.',
    windows:
      'Janelas nesse dia: 06:00 a 07:15, qualquer esporte; 12:00 a 13:00, só natação; 17:00 a 18:00, bike e corrida; 19:00 a 20:00, bike, corrida e natação.',
    forms: {
      move: 'Mover',
      swap: 'Trocar com outro treino',
      replace: 'Substituir',
      length: 'Alterar a duração',
      level: 'Alterar o nível',
    },
    swapWith: ['Trocar com', 'Escolha um treino'],
    template: [
      'Modelo de treino',
      'Escolha um modelo de treino',
      'Short intervals, bike',
      'Short run intervals, corrida',
    ],
    level: ['Nível', 'Escolha um nível', 'Nível 1', 'Nível 2'],
    length: ['Duração', 'Escolha uma duração', '45 min', '1 h'],
    replaceHelp:
      'Um treino leve mantém a duração deste; a duração de um treino-chave é definida pelo modelo e pelo nível dele.',
    replaceHelpFixed:
      'Este treino é sempre o mesmo, qualquer que seja a duração do treino que ele substitui.',
    add: 'Adicionar um treino',
    makeAgain: 'Refazer',
    remove: 'Remover esta semana',
    question:
      'Remover os treinos da semana de 18 de jan. de 2027 a 24 de jan. de 2027?',
    removes: [
      'Todos os treinos de hoje em diante são excluídos, em uma única alteração. Você vê o que ela muda antes que seja aplicada.',
      'Os treinos de dias que já passaram permanecem.',
      'Se um treino foi publicado, o evento dele é removido do Intervals.icu na próxima publicação.',
    ],
    previewRemoval: 'Pré-visualizar a remoção',
    keep: 'Manter a semana',
  },
  {
    language: 'es',
    week: 'Semana del 18 ene 2027 al 24 ene 2027',
    session: `${RIDE}, el miércoles a las 17:30`,
    other: 'Endurance ride outdoors, el sábado a las 07:30',
    change: 'Modificar',
    actionsFor: 'Acciones de la sesión',
    actions: [
      'Mover',
      'Intercambiar con…',
      'Reemplazar',
      'Modificar la duración',
      'Modificar el nivel',
      'Omitir',
      'Eliminar',
      'Bloquear',
      'Desbloquear',
    ],
    askTheCoach: 'Pide al entrenador que modifique esta sesión.',
    close: 'Cerrar',
    preview: 'Previsualizar',
    previewing: 'Previsualizando…',
    day: ['Día', 'Elige un día', 'jueves, 21 ene'],
    start: 'Inicio',
    noWindow: 'Ninguna franja ese día.',
    windows:
      'Franjas de ese día: 06:00 a 07:15, cualquier deporte; 12:00 a 13:00, solo natación; 17:00 a 18:00, bici y carrera; 19:00 a 20:00, bici, carrera y natación.',
    forms: {
      move: 'Mover',
      swap: 'Intercambiar con otra sesión',
      replace: 'Reemplazar',
      length: 'Modificar la duración',
      level: 'Modificar el nivel',
    },
    swapWith: ['Intercambiar con', 'Elige una sesión'],
    template: [
      'Plantilla de sesión',
      'Elige una plantilla de sesión',
      'Short intervals, bici',
      'Short run intervals, carrera',
    ],
    level: ['Nivel', 'Elige un nivel', 'Nivel 1', 'Nivel 2'],
    length: ['Duración', 'Elige una duración', '45 min', '1 h'],
    replaceHelp:
      'Una sesión suave conserva la duración de esta; la duración de una sesión clave la definen su plantilla y su nivel.',
    replaceHelpFixed:
      'Esta sesión es siempre la misma, sea cual sea la duración de la que reemplaza.',
    add: 'Añadir una sesión',
    makeAgain: 'Rehacer',
    remove: 'Quitar esta semana',
    question:
      '¿Quitar las sesiones de la semana del 18 ene 2027 al 24 ene 2027?',
    removes: [
      'Todas las sesiones de hoy en adelante se eliminan, en un solo cambio. Ves lo que modifica antes de que se aplique.',
      'Las sesiones de días que ya pasaron permanecen.',
      'Si una sesión se publicó, su evento se quita de Intervals.icu en la próxima publicación.',
    ],
    previewRemoval: 'Previsualizar lo que se quita',
    keep: 'Mantener la semana',
  },
] as const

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

/** Wednesday's ride of the example, which the tests change. */
const CHANGED = commandsPreviewExample.before.sessions[1]!.id

/** The example's options, with Wednesday's ride taking every action and Thursday's windows of every kind. */
const OPTIONS: EditOptions = {
  ...commandsOptionsExample,
  days: commandsOptionsExample.days.map((one) =>
    one.date === '2027-01-21'
      ? {
          ...one,
          windows: [
            { start: '06:00', end: '07:15', sports: null },
            { start: '12:00', end: '13:00', sports: ['swim'] },
            { start: '17:00', end: '18:00', sports: ['bike', 'run'] },
            { start: '19:00', end: '20:00', sports: ['bike', 'run', 'swim'] },
          ],
        }
      : one.date === '2027-01-22'
        ? { ...one, windows: [] }
        : one,
  ),
  sessions: commandsOptionsExample.sessions.map((one) =>
    one.id === CHANGED
      ? {
          ...one,
          takes: [
            'move_session',
            'swap_sessions',
            'replace_session',
            'resize_session',
            'change_level',
            'skip_session',
            'delete_session',
            'lock_session',
            'unlock_session',
          ],
          lengths: [2700, 3600],
          levels: 2,
        }
      : one,
  ),
  templates: [
    { ...commandsOptionsExample.templates[0]!, levels: 2 },
    {
      ...commandsOptionsExample.templates[0]!,
      id: 'made_up_run',
      name: 'Short run intervals',
      sport: 'run',
    },
    { ...commandsOptionsExample.templates[2]!, lengths: [2700, 3600] },
    commandsOptionsExample.templates.at(-1)!,
  ],
}

type Handler = () => Response | Promise<Response>

describe.each(SAID)('the editor of a week in $language', (said) => {
  async function openWeek({
    options = OPTIONS,
    week = WEEK,
    preview = json(commandsPreviewExample),
  }: {
    options?: EditOptions
    week?: PlannedWeek
    preview?: Handler
  } = {}) {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      ...noReportRoutes,
      'GET /api/v1/plan': json(PLAN),
      'GET /api/v1/plan/weeks?from=2027-01-20&to=2027-01-24': json({
        weeks: [week],
      }),
      'GET /api/v1/commands/options?week_start=2027-01-18': json(options),
      'GET /api/v1/publish/status': json(publishStatusExample),
      'POST /api/v1/commands/preview': preview,
    })
    renderApp('/planning')
    const region = await screen.findByRole('region', { name: said.week })
    await within(region).findByRole('button', { name: said.add })
    return { user: userEvent.setup(), region }
  }

  type User = ReturnType<typeof userEvent.setup>

  /** Open the actions of Wednesday's ride. */
  async function openActions(user: User, region: HTMLElement) {
    const change = within(region).getByRole('button', {
      name: `${said.change}: ${said.session}`,
    })
    expect(change).toHaveTextContent(said.change)
    await user.click(change)
    return within(
      within(region).getByRole('group', {
        name: `${said.actionsFor}: ${said.session}`,
      }),
    )
  }

  type Queries = ReturnType<typeof within>

  /** Press an action, and the form it opens. */
  async function openForm(
    user: User,
    actions: Queries,
    action: string,
    form: string,
  ) {
    await user.click(actions.getByRole('button', { name: action }))
    return within(
      actions.getByRole('form', { name: `${form}: ${said.session}` }),
    )
  }

  const choices = (form: Queries, name: string) =>
    within(form.getByRole('combobox', { name }))
      .getAllByRole('option')
      .map((one) => one.textContent)

  it('names a session’s actions, and what the coach is asked of one it wrote', async () => {
    const { user, region } = await openWeek()
    const actions = await openActions(user, region)

    expect(
      actions.getAllByRole('button').map((one) => one.textContent),
    ).toEqual([...said.actions, said.close])
    expect(actions.queryByText(said.askTheCoach)).toBeNull()
  })

  it('says to ask the coach for what a session it wrote does not take', async () => {
    const { user, region } = await openWeek({
      week: {
        ...WEEK,
        sessions: WEEK.sessions.map((one) =>
          one.id === CHANGED ? { ...one, written: true } : one,
        ),
      },
      options: {
        ...OPTIONS,
        sessions: OPTIONS.sessions.map((one) =>
          one.id === CHANGED ? { ...one, takes: ['skip_session'] } : one,
        ),
      },
    })
    const actions = await openActions(user, region)

    expect(actions.getByText(said.askTheCoach)).toBeInTheDocument()
  })

  it('moves a session: the day, the start and the windows of the day', async () => {
    const { user, region } = await openWeek()
    const actions = await openActions(user, region)
    const form = await openForm(user, actions, said.actions[0], said.forms.move)

    const [day, none, thursday] = said.day
    expect(choices(form, day)[0]).toBe(none)
    expect(choices(form, day)).toContain(thursday)
    const field = form.getByRole('combobox', { name: day })
    await user.selectOptions(field, '2027-01-21')
    expect(field).toHaveAccessibleDescription(said.windows)
    expect(form.getByLabelText(said.start)).toHaveValue('17:30')
    await user.selectOptions(field, '2027-01-22')
    expect(field).toHaveAccessibleDescription(said.noWindow)
    expect(form.getByRole('button', { name: said.preview })).toBeEnabled()
  })

  it('swaps, replaces, and changes a length and a level', async () => {
    const { user, region } = await openWeek()
    const actions = await openActions(user, region)

    const swap = await openForm(user, actions, said.actions[1], said.forms.swap)
    expect(choices(swap, said.swapWith[0])).toEqual([
      said.swapWith[1],
      said.other,
    ])

    const replace = await openForm(
      user,
      actions,
      said.actions[2],
      said.forms.replace,
    )
    const [template, noTemplate, ...templates] = said.template
    expect(choices(replace, template).slice(0, 3)).toEqual([
      noTemplate,
      ...templates,
    ])
    const field = replace.getByRole('combobox', { name: template })
    expect(field).toHaveAccessibleDescription(said.replaceHelp)
    await user.selectOptions(field, 'benchmark_ride')
    expect(field).toHaveAccessibleDescription(said.replaceHelpFixed)
    await user.selectOptions(field, 'made_up_run')
    const [level, ...levels] = said.level
    expect(choices(replace, level).slice(0, 3)).toEqual(levels)

    const length = await openForm(
      user,
      actions,
      said.actions[3],
      said.forms.length,
    )
    expect(choices(length, said.length[0])).toEqual(said.length.slice(1))

    const change = await openForm(
      user,
      actions,
      said.actions[4],
      said.forms.level,
    )
    expect(choices(change, level)).toEqual(levels)
  })

  it('says that a preview is on its way, and shows the server’s refusal of it in the form', async () => {
    let answer = (_response: Response) => {}
    const { user, region } = await openWeek({
      preview: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })
    const actions = await openActions(user, region)
    const form = await openForm(
      user,
      actions,
      said.actions[3],
      said.forms.length,
    )
    await user.selectOptions(form.getByRole('combobox'), '3600')
    await user.click(form.getByRole('button', { name: said.preview }))

    expect(form.getByRole('button', { name: said.previewing })).toBeDisabled()
    answer(Response.json({ detail: 'Made-up refusal' }, { status: 422 }))
    expect(await form.findByRole('alert')).toHaveTextContent('Made-up refusal.')
  })

  it('adds a session, and closes its form', async () => {
    const { user, region } = await openWeek()
    const add = within(region).getByRole('button', { name: said.add })
    await user.click(add)

    const form = within(within(region).getByRole('form', { name: said.add }))
    const [template] = said.template
    expect(choices(form, said.day[0])[0]).toBe(said.day[1])
    expect(form.getByLabelText(said.start)).toBeInTheDocument()
    await user.selectOptions(
      form.getByRole('combobox', { name: template }),
      'bike_endurance_trainer',
    )
    expect(choices(form, said.length[0])).toEqual(said.length.slice(1))
    await user.click(within(region).getByRole('button', { name: said.close }))
    expect(within(region).queryByRole('form', { name: said.add })).toBeNull()
  })

  it('offers the week made again, with the server’s refusal under it', async () => {
    const { user, region } = await openWeek({
      preview: () =>
        Response.json({ detail: 'Made-up refusal' }, { status: 422 }),
    })
    await user.click(
      within(region).getByRole('button', { name: said.makeAgain }),
    )

    expect(await within(region).findByRole('alert')).toHaveTextContent(
      'Made-up refusal.',
    )
  })

  it('asks before the week is removed, and says what goes and what stays', async () => {
    const { user, region } = await openWeek()
    await user.click(within(region).getByRole('button', { name: said.remove }))

    const question = within(region).getByRole('group', { name: said.question })
    expect(question).toHaveAccessibleDescription(said.removes.join(' '))
    expect(
      within(question).getByRole('button', { name: said.previewRemoval }),
    ).toBeEnabled()
    await user.click(within(question).getByRole('button', { name: said.keep }))
    await waitFor(() => expect(question).not.toBeInTheDocument())
  })
})

/** The server refuses such a change in the words the screen says by itself, less the last stop. */
it.each(LANGUAGES)('asks the coach as the server does, in %s', (language) => {
  const refusal = serverWords.find(
    (one) => one.en === 'Ask the coach to change this session',
  )

  expect(
    refusal,
    'mock/words.json does not hold the refusal: export the words again',
  ).toBeDefined()
  expect(editorWords[language].askTheCoach).toBe(`${refusal![language]}.`)
})

it.each(LANGUAGES)('says no two actions alike, in %s', (language) => {
  const names = Object.values<string>(actionWords[language])
  expect(new Set(names).size).toBe(names.length)
})
