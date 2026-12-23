import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { loggedIn, stubBackend } from '../test/backend'
import { coachOffRoutes } from '../test/coach'
import { nothingToOfferRoutes } from '../test/editOptions'
import {
  planExample,
  planWeeksExample,
  publishStatusExample,
} from '../test/examples'
import { accountLanguageRoutes, speaking } from '../test/language'
import { renderApp } from '../test/render'
import { noReportRoutes } from '../test/report'

/** Planning in Portuguese and Spanish, from the made-up examples. */

async function open(language: 'pt' | 'es') {
  speaking(language)
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...accountLanguageRoutes(language),
    ...coachOffRoutes,
    'GET /api/v1/plan': () => Response.json(planExample),
    'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13': () =>
      Response.json({ weeks: [planWeeksExample.weeks[0]!] }),
    'GET /api/v1/publish/status': () => Response.json(publishStatusExample),
    ...nothingToOfferRoutes,
    ...noReportRoutes,
  })
  renderApp('/planning')
}

describe('the sections of Planning', () => {
  it.each([
    [
      'pt',
      'Nesta página',
      [
        'Semana de 7 de dez. de 2026 a 13 de dez. de 2026',
        'Publicar',
        'Relatório semanal',
        'Gerar',
        'A estrutura do plano',
        'Feito a partir de',
      ],
    ],
    [
      'es',
      'En esta página',
      [
        'Semana del 7 dic 2026 al 13 dic 2026',
        'Publicar',
        'Informe semanal',
        'Generar',
        'La estructura del plan',
        'Hecho a partir de',
      ],
    ],
  ] as const)(
    'are named alike in their headings and their links in %s',
    async (language, onThisPage, names) => {
      await open(language)

      const links = within(
        await screen.findByRole('navigation', { name: onThisPage }),
      ).getAllByRole('link')
      expect(links.map((link) => link.textContent)).toEqual(names)
      expect(
        screen
          .getAllByRole('heading', { level: 2 })
          .map((heading) => heading.textContent),
      ).toEqual(names)
    },
  )
})
