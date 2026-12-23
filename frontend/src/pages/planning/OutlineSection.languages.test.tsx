import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { StoredPlan } from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import { nothingToOfferRoutes } from '../../test/editOptions'
import {
  planExample,
  planWeeksExample,
  publishStatusExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { noReportRoutes } from '../../test/report'

/**
 * The outline in Portuguese and Spanish, from the made-up example with some of
 * it changed. The server's sentence is as it was given, in English, and an
 * event's name is the athlete's own.
 */

const SAID = [
  {
    language: 'pt',
    outline: 'A estrutura do plano',
    goal: 'Objetivo: A made-up gran fondo em 3 de jan. de 2027.',
    later:
      'Mais adiante: A made-up autumn classic, 18 de abr. de 2027, ainda sem plano.',
    oneRead: 'O plano também leva em conta: Prova C em 18 de dez. de 2026.',
    severalRead:
      'O plano também leva em conta: Prova C em 16 de dez. de 2026, Prova B em 26 de dez. de 2026 (3 dias mais leves) e Prova C em 30 de dez. de 2026.',
    noEvent: 'Sem prova: o plano é de oito semanas de base.',
    noAEvent: 'Sem prova A: o plano é de oito semanas de base.',
    phases: 'Fases',
    base: 'Base, com foco na bike: 7 – 20 de dez. de 2026',
    taper: 'Polimento: 21 de dez. de 2026 – 3 de jan. de 2027',
    warning:
      'Aviso: não é possível criar nenhuma semana nesta fase. No session of this phase fits the windows of the weekly template.',
    weeks: 'As semanas da estrutura do plano',
    columns: [
      'Semana de',
      'Fase',
      'Tipo',
      'Dias planejados',
      'Carga-alvo',
      'Carga-alvo definida por',
      'Gerada',
    ],
    rows: [
      [
        '7 de dez. de 2026',
        'Base',
        'Construção',
        '7',
        '380,0',
        'Progressão do plano',
        'Sim',
      ],
      [
        '21 de dez. de 2026',
        'Polimento',
        'Polimento',
        '7',
        '0,0',
        'Máximo que cabe na sua disponibilidade',
        'Não',
      ],
    ],
  },
  {
    language: 'es',
    outline: 'La estructura del plan',
    goal: 'Objetivo: A made-up gran fondo el 3 ene 2027.',
    later: 'Más adelante: A made-up autumn classic, 18 abr 2027, aún sin plan.',
    oneRead: 'El plan también tiene en cuenta: Prueba C el 18 dic 2026.',
    severalRead:
      'El plan también tiene en cuenta: Prueba C el 16 dic 2026, Prueba B el 26 dic 2026 (3 días más suaves) y Prueba C el 30 dic 2026.',
    noEvent: 'Sin prueba: el plan es de ocho semanas de base.',
    noAEvent: 'Sin prueba A: el plan es de ocho semanas de base.',
    phases: 'Fases',
    base: 'Base, con enfoque en la bici: 7–20 dic 2026',
    taper: 'Afinamiento: 21 dic 2026 – 3 ene 2027',
    warning:
      'Aviso: no se puede crear ninguna semana en esta fase. No session of this phase fits the windows of the weekly template.',
    weeks: 'Las semanas de la estructura del plan',
    columns: [
      'Semana del',
      'Fase',
      'Tipo',
      'Días planificados',
      'Carga objetivo',
      'Carga objetivo definida por',
      'Generada',
    ],
    rows: [
      [
        '7 dic 2026',
        'Base',
        'Construcción',
        '7',
        '380,0',
        'Progresión del plan',
        'Sí',
      ],
      [
        '21 dic 2026',
        'Afinamiento',
        'Afinamiento',
        '7',
        '0,0',
        'Máximo que cabe en tu disponibilidad',
        'No',
      ],
    ],
  },
] as const

const PLAN = planExample.plan!

/** The texts of the lines between the section's heading and its phases. */
const lines = (region: HTMLElement) =>
  Array.from(region.querySelectorAll(':scope > p'), (one) => one.textContent)

describe.each(SAID)('the outline in $language', (said) => {
  async function show(changed: Partial<StoredPlan> = {}) {
    speaking(said.language)
    const plan = { ...PLAN, ...changed }
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      'GET /api/v1/plan': () => Response.json({ ...planExample, plan }),
      'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13': () =>
        Response.json({ weeks: [planWeeksExample.weeks[0]!] }),
      'GET /api/v1/publish/status': () => Response.json(publishStatusExample),
      ...nothingToOfferRoutes,
      ...noReportRoutes,
    })
    renderApp('/planning')
    return await screen.findByRole('region', { name: said.outline })
  }

  it('names its goal, the events the plan read and the later ones', async () => {
    expect(lines(await show())).toEqual([said.goal, said.oneRead, said.later])
  })

  it('joins the events the plan read as the language joins a list', async () => {
    const region = await show({
      events: [
        { day: '2026-12-16', priority: 'C', light_days: 0 },
        { day: '2026-12-26', priority: 'B', light_days: 3 },
        { day: '2026-12-30', priority: 'C', light_days: 0 },
      ],
    })

    expect(within(region).getByText(said.severalRead)).toBeInTheDocument()
  })

  it('says a plan with no event', async () => {
    expect(
      lines(await show({ event: null, events: [], later_events: [] })),
    ).toEqual([said.noEvent])
  })

  it('says "A" beside another event the plan read', async () => {
    expect(lines(await show({ event: null, later_events: [] }))).toEqual([
      said.noAEvent,
      said.oneRead,
    ])
  })

  it('lists its phases with their focus and days, and warns before the server’s sentence', async () => {
    const [base, taper] = PLAN.phases
    const region = await show({ phases: [{ ...base!, focus: 'bike' }, taper!] })

    const items = within(
      within(region).getByRole('list', { name: said.phases }),
    ).getAllByRole('listitem')
    // A range is written by the browser, which may put thin spaces round its dash.
    expect(
      items.map((one) => one.textContent.replace(/[\u2009\u202f]/g, ' ')),
    ).toEqual([said.base, `${said.taper}${said.warning}`])
  })

  it('has its table in the language, under its caption', async () => {
    const region = await show()

    const [head, ...rows] = within(
      within(region).getByRole('table', { name: said.weeks }),
    )
      .getAllByRole('row')
      .map((row) => Array.from(row.children, (cell) => cell.textContent))
    expect(head).toEqual(said.columns)
    expect([rows[0], rows[2]]).toEqual(said.rows)
  })
})
