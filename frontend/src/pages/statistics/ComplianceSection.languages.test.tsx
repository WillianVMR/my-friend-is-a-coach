import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { loggedIn, stubBackend } from '../../test/backend'
import {
  loadExample,
  powerCurveExample,
  thresholdsExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { figures } from '../../test/read'
import { renderApp } from '../../test/render'
import { weekBarsRoutes } from '../../test/statistics'

/** Sessions done as planned in Portuguese and Spanish, from the made-up example. */

const NBSP = '\u00a0'

describe.each([
  {
    language: 'pt',
    heading: 'Treinos feitos como planejado',
    sessions: 'Treinos',
    all: 'Todos',
    key: 'Treinos-chave',
    one: '1 de 1 treino avaliado feito como planejado (100%)',
    noneJudged: 'Nenhum treino avaliado ainda.',
    fourWeeks: 'Quatro semanas',
    several: '3 de 6 treinos avaliados feitos como planejado (50%)',
    unplanned: 'Atividades fora do plano: 1',
    weekShown: 'Semana mostrada',
    figures: {
      Semana: '23 de nov. de 2026 (em andamento)',
      'Feito como planejado': '1',
      'Acima do planejado': '0',
      Parcial: '0',
      'Não feito': '0',
      'Ainda não avaliado': '4',
    },
    showTable: 'Mostrar como tabela',
    caption: 'Treinos-chave por semana e classe',
    noPlan: 'Nenhum plano foi gerado para esta semana.',
  },
  {
    language: 'es',
    heading: 'Sesiones hechas según lo planificado',
    sessions: 'Sesiones',
    all: 'Todas',
    key: 'Sesiones clave',
    one: `1 de 1 sesión evaluada hecha según lo planificado (100${NBSP}%)`,
    noneJudged: 'Ninguna sesión evaluada todavía.',
    fourWeeks: 'Cuatro semanas',
    several: `3 de 6 sesiones evaluadas hechas según lo planificado (50${NBSP}%)`,
    unplanned: 'Actividades fuera del plan: 1',
    weekShown: 'Semana mostrada',
    figures: {
      Semana: '23 nov 2026 (en curso)',
      'Hecha según lo planificado': '1',
      'Por encima de lo planificado': '0',
      Parcial: '0',
      'No hecha': '0',
      'Aún sin evaluar': '4',
    },
    showTable: 'Mostrar como tabla',
    caption: 'Sesiones clave por semana y clase',
    noPlan: 'No se generó ningún plan para esta semana.',
  },
] as const)('the sessions done as planned in $language', (said) => {
  it('names its controls, the week shown and the table', async () => {
    const user = userEvent.setup()
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      'GET /api/v1/athlete/thresholds': () => Response.json(thresholdsExample),
      'GET /api/v1/stats/load?sport=all': () => Response.json(loadExample),
      'GET /api/v1/stats/power-curve': () => Response.json(powerCurveExample),
      ...weekBarsRoutes,
    })
    renderApp('/statistics')
    const section = await screen.findByRole('region', { name: said.heading })
    // The space before a percent sign is part of what is said.
    const says = (text: string) =>
      expect(
        within(section).getByText(text, { normalizer: (one) => one }),
      ).toBeInTheDocument()

    const sessions = await within(section).findByRole('group', {
      name: said.sessions,
    })
    expect(
      within(sessions).getByRole('radio', { name: said.all }),
    ).toBeChecked()
    says(said.one)
    expect(
      figures(within(section).getByRole('group', { name: said.weekShown })),
    ).toEqual(said.figures)

    await user.click(
      within(section).getByRole('radio', { name: said.fourWeeks }),
    )
    says(said.several)
    says(said.unplanned)

    await user.click(within(section).getByRole('radio', { name: said.key }))
    await user.click(
      within(section).getByRole('button', { name: said.showTable }),
    )
    const table = within(section).getByRole('table', { name: said.caption })
    expect(within(table).getByRole('cell', { name: said.noPlan })).toBeVisible()
  })

  it('says that none is judged yet', async () => {
    const user = userEvent.setup()
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      'GET /api/v1/athlete/thresholds': () => Response.json(thresholdsExample),
      'GET /api/v1/stats/load?sport=all': () => Response.json(loadExample),
      'GET /api/v1/stats/power-curve': () => Response.json(powerCurveExample),
      ...weekBarsRoutes,
    })
    renderApp('/statistics')
    const section = await screen.findByRole('region', { name: said.heading })

    await user.click(
      await within(section).findByRole('radio', { name: said.key }),
    )

    expect(within(section).getByText(said.noneJudged)).toBeInTheDocument()
  })
})
