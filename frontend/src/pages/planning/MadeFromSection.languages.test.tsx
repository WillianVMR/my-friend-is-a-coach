import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { MadeFrom, StoredPlan } from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import { nothingToOfferRoutes } from '../../test/editOptions'
import {
  planExample,
  planWeeksExample,
  publishStatusExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { figures } from '../../test/read'
import { renderApp } from '../../test/render'
import { noReportRoutes } from '../../test/report'

/**
 * What a plan was made from, in Portuguese and Spanish, from the made-up
 * example with some of it changed. The names of the methodology and of a
 * template, and the rules' sentences, are as they were given, in English.
 */

const SAID = [
  {
    language: 'pt',
    madeFrom: 'Feito a partir de',
    group: 'A partir do que o plano foi feito',
    bike: {
      'Feito em': '2 de dez. de 2026',
      Metodologia: 'Polarized 80/20',
      FTP: '250 W',
      LTHR: '160 bpm',
      'Carga de referência': '350,0',
      'Condicionamento antes da semana': '41,5',
      'Histórico de carga da bike até': '2 de dez. de 2026',
    },
    several: {
      'Feito em': '2 de dez. de 2026',
      Metodologia: 'Polarized 80/20',
      FTP: '250 W',
      LTHR: 'Nenhum',
      'Ritmo de limiar': '4:30/km',
      CSS: '1:40/100 m',
      'LTHR da corrida': '170 bpm',
      'Carga de referência': '350,0',
      'Condicionamento antes da semana': '41,5',
      'Histórico de carga até': 'Nenhum histórico',
    },
    distance: 'Treinos-chave para a meia distância.',
    applied:
      'Os limiares são os que foram aplicados a esta semana depois que o plano foi feito.',
    fileChanged:
      'Polarized 80/20. O arquivo dela mudou desde que o plano foi feito.',
    notInstalled: 'polarized_80_20. Ela não está mais instalada.',
    rules: 'As regras semanais',
    confirmed:
      'Confirmado a partir do relatório da semana de 30 de nov. de 2026, escrito em 7 de dez. de 2026, 00:27.',
    levels: 'Short intervals: do nível 2 para o nível 3.',
    nothing: 'Elas não mudaram nada neste plano.',
  },
  {
    language: 'es',
    madeFrom: 'Hecho a partir de',
    group: 'A partir de qué se hizo el plan',
    bike: {
      'Hecho el': '2 dic 2026',
      Metodología: 'Polarized 80/20',
      FTP: '250 W',
      LTHR: '160 bpm',
      'Carga de referencia': '350,0',
      'Condición física antes de la semana': '41,5',
      'Historial de carga de la bici hasta': '2 dic 2026',
    },
    several: {
      'Hecho el': '2 dic 2026',
      Metodología: 'Polarized 80/20',
      FTP: '250 W',
      LTHR: 'Ninguno',
      'Ritmo umbral': '4:30/km',
      CSS: '1:40/100 m',
      'LTHR de la carrera a pie': '170 bpm',
      'Carga de referencia': '350,0',
      'Condición física antes de la semana': '41,5',
      'Historial de carga hasta': 'Ningún historial',
    },
    distance: 'Sesiones clave para la media distancia.',
    applied:
      'Los umbrales son los que se aplicaron a esta semana después de que se hizo el plan.',
    fileChanged:
      'Polarized 80/20. Su archivo cambió desde que se hizo el plan.',
    notInstalled: 'polarized_80_20. Ya no está instalada.',
    rules: 'Las reglas semanales',
    confirmed:
      'Confirmado a partir del informe de la semana del 30 nov 2026, escrito el 7 dic 2026, 00:27.',
    levels: 'Short intervals: del nivel 2 al nivel 3.',
    nothing: 'No cambiaron nada en este plan.',
  },
] as const

const PLAN = planExample.plan!
const CHANGES = PLAN.made_from.adaptation!.changes

describe.each(SAID)('Made from in $language', (said) => {
  async function show(
    from: Partial<MadeFrom> = {},
    changed: Partial<StoredPlan> = {},
  ) {
    speaking(said.language)
    const plan = {
      ...PLAN,
      made_from: { ...PLAN.made_from, ...from },
      ...changed,
    }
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
    return await screen.findByRole('region', { name: said.madeFrom })
  }

  const read = (region: HTMLElement) =>
    figures(within(region).getByRole('group', { name: said.group }))

  it('names the figures of a bike’s plan', async () => {
    expect(read(await show())).toEqual(said.bike)
  })

  it('names those of several sports, with no LTHR and no series', async () => {
    const region = await show({
      lthr: null,
      threshold_pace: 270,
      css: 100,
      run_lthr: 170,
      series_last_day: null,
    })

    expect(read(region)).toEqual(said.several)
  })

  it('says the distance, and that the thresholds were applied', async () => {
    const region = await show({ distance: 'half', thresholds_applied: true })

    expect(within(region).getByText(said.distance)).toBeInTheDocument()
    expect(within(region).getByText(said.applied)).toBeInTheDocument()
  })

  it.each([
    [said.fileChanged, { ...PLAN.methodology, changed: true }],
    [said.notInstalled, { ...PLAN.methodology, name: null, installed: false }],
  ])(
    'says after the methodology’s name or id: %s',
    async (sentence, methodology) => {
      expect(
        within(await show({}, { methodology })).getByText(sentence),
      ).toBeInTheDocument()
    },
  )

  it('says the report and the levels the rules moved, before the server’s sentence', async () => {
    const region = await show({
      adaptation: {
        report: {
          id: '0192b0c4-7a30-7000-8000-000000000001',
          week_start: '2026-11-30',
          made_at: '2026-12-07T00:27:00Z',
        },
        changes: CHANGES,
      },
    })

    expect(
      within(region).getByRole('heading', { level: 3, name: said.rules }),
    ).toBeInTheDocument()
    expect(within(region).getByText(said.confirmed)).toBeInTheDocument()
    expect(within(region).getByRole('listitem')).toHaveTextContent(
      `${said.levels} Enough sessions at this level count, so the level goes up by one.`,
    )
  })

  it('says that the rules changed nothing', async () => {
    const region = await show({ adaptation: { report: null, changes: [] } })

    expect(within(region).getByText(said.nothing)).toBeInTheDocument()
  })
})
