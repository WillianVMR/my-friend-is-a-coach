import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Plan } from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import { nothingToOfferRoutes } from '../../test/editOptions'
import {
  adaptationPlanningExample,
  planExample,
  planWeeksExample,
  publishStatusExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { noReportRoutes, REPORT_READ, REPORT_RUN } from '../../test/report'

/**
 * The Generate block and the question before a week is replaced, in Portuguese
 * and Spanish, from the made-up examples. The server's sentences are as the
 * stubbed server sends them, in English.
 */

const SAID = [
  {
    language: 'pt',
    generate: 'Gerar',
    makes: '“Gerar” cria a semana de 7 de dez. de 2026 a 13 de dez. de 2026.',
    planned: 'Essa semana já está planejada.',
    again: 'Gerar de novo',
    fromReport: 'Gerar a partir do relatório',
    before: 'Antes de poder gerar uma semana:',
    changeGoal: 'Altere o objetivo em Configurações',
    changed:
      'O relatório mudou quando foi escrito de novo. Leia-o acima e depois pressione outra vez “Gerar a partir do relatório”.',
    question:
      'Substituir a semana de 7 de dez. de 2026 a 13 de dez. de 2026? A semana que está planejada agora continua registrada e deixa de ser mostrada.',
    edited:
      'Esta semana tem alterações feitas à mão. Ao substituir a semana, elas são descartadas.',
    published:
      'Se esta semana foi publicada, os eventos dela são removidos do Intervals.icu na próxima publicação.',
    replaceIt: 'Substituir a semana',
    keepIt: 'Manter a semana',
  },
  {
    language: 'es',
    generate: 'Generar',
    makes: '«Generar» crea la semana del 7 dic 2026 al 13 dic 2026.',
    planned: 'Esa semana ya está planificada.',
    again: 'Generar de nuevo',
    fromReport: 'Generar a partir del informe',
    before: 'Antes de poder generar una semana:',
    changeGoal: 'Modifica el objetivo en Configuración',
    changed:
      'El informe cambió cuando se escribió de nuevo. Léelo arriba y después pulsa otra vez «Generar a partir del informe».',
    question:
      '¿Reemplazar la semana del 7 dic 2026 al 13 dic 2026? La semana que está planificada ahora sigue registrada y deja de mostrarse.',
    edited:
      'Esta semana tiene cambios hechos a mano. Al reemplazar la semana, se descartan.',
    published:
      'Si esta semana se publicó, sus eventos se quitan de Intervals.icu en la próxima publicación.',
    replaceIt: 'Reemplazar la semana',
    keepIt: 'Mantener la semana',
  },
] as const

const json = (body: unknown) => () => Response.json(body)

/** Nothing generated yet: Generate makes the example's next week. */
const READY: Plan = {
  ...planExample,
  next: { ...planExample.next!, planned: false, edited: false },
  plan: null,
}

describe.each(SAID)('Generate in $language', (said) => {
  async function open(
    plan: Plan,
    routes: Record<string, () => Response> = {},
  ): Promise<HTMLElement> {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      'GET /api/v1/plan': json(plan),
      'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13': json({
        weeks: [planWeeksExample.weeks[0]!],
      }),
      'GET /api/v1/publish/status': json(publishStatusExample),
      ...nothingToOfferRoutes,
      ...noReportRoutes,
      ...routes,
    })
    renderApp('/planning')
    return await screen.findByRole('region', { name: said.generate })
  }

  it('says which week it makes, on a button named as its section', async () => {
    const block = await open(READY)

    expect(within(block).getByText(said.makes)).toBeInTheDocument()
    expect(within(block).queryByText(said.planned)).toBeNull()
    expect(
      within(block).getByRole('button', { name: said.generate }),
    ).toBeEnabled()
  })

  it('asks before it replaces a week, with its days and what is lost', async () => {
    const user = userEvent.setup()
    const block = await open({
      ...planExample,
      next: { ...planExample.next!, edited: true },
    })
    expect(within(block).getByText(said.planned)).toBeInTheDocument()

    await user.click(within(block).getByRole('button', { name: said.again }))

    const question = within(block).getByRole('group', { name: said.question })
    expect(question).toHaveAccessibleDescription(
      `${said.edited} ${said.published}`,
    )
    expect(
      within(question)
        .getAllByRole('button')
        .map((one) => one.textContent),
    ).toEqual([said.replaceIt, said.keepIt])
  })

  it('puts the link to the goal after the server’s sentence, and one stop', async () => {
    const block = await open({
      ...READY,
      not_meant_for_goal: 'Made up, not meant for the goal.',
    })

    const link = within(block).getByRole('link', { name: said.changeGoal })
    expect(link).toHaveAttribute('href', '/settings#goal')
    expect(link.parentElement).toHaveTextContent(
      `Made up, not meant for the goal. ${said.changeGoal}.`,
    )
  })

  it('says what is missing in the server’s sentences, under words of its own', async () => {
    const block = await open({
      ...READY,
      missing: [
        { case: 'no_methodology', sentence: 'Made up, no methodology.' },
      ],
    })

    expect(within(block).getByText(said.before)).toBeInTheDocument()
    expect(
      within(block).getByRole('link', { name: 'Made up, no methodology.' }),
    ).toBeInTheDocument()
  })

  it('names the button as it reads when the report changed at the press', async () => {
    const user = userEvent.setup()
    const report = adaptationPlanningExample.report!
    const block = await open(READY, {
      [REPORT_READ]: json(adaptationPlanningExample),
      [REPORT_RUN]: json({
        stored: true,
        report: { ...report, id: '0192b0c4-7a30-7000-8000-000000000099' },
      }),
    })

    await user.click(
      await within(block).findByRole('button', { name: said.fromReport }),
    )

    await waitFor(() =>
      expect(within(block).getByRole('alert')).toHaveTextContent(said.changed),
    )
  })
})
