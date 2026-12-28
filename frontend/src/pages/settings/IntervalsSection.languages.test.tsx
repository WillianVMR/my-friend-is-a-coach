import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Backfill, SyncStatus } from '../../api/types'
import { stubBackend } from '../../test/backend'
import {
  syncBackfillExample,
  syncRefusedExample,
  syncRunExample,
  syncStatusExample,
} from '../../test/examples'
import { speaking } from '../../test/language'
import { figures } from '../../test/read'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'

/**
 * The Intervals.icu section of Settings in Portuguese and Spanish: how the
 * connection stands, a sync, a history import and the question about missing
 * activities. Every count and day is the examples' or made up, and the
 * server's sentences are as the stubbed server sends them. The key, what waits
 * and Garmin have tests of their own.
 */

const SAID = [
  {
    language: 'pt',
    refused: {
      many: 'A última sincronização foi recusada em 29 de nov. de 2026, 06:10. Motivo: Made-up refusal. O período consultado foi 30 de nov. de 2024 – 30 de nov. de 2026. A primeira que falta é de 3 de mar. de 2025, e a última, de 28 de jun. de 2025. Enquanto essas atividades faltarem, toda sincronização é recusada e não traz nada. Use “Importar histórico”, abaixo: a importação pergunta antes de aceitar que elas não existem mais.',
      one: 'A última sincronização foi recusada. Motivo: Made-up refusal. O período consultado foi 30 de nov. de 2024 – 30 de nov. de 2026. A que falta é de 3 de mar. de 2025. Enquanto essa atividade faltar, toda sincronização é recusada e não traz nada. Use “Importar histórico”, abaixo: a importação pergunta antes de aceitar que ela não existe mais.',
    },
    question: {
      heading: 'Faltam atividades no Intervals.icu',
      many: 'O período consultado pela importação foi 30 de nov. de 2024 – 30 de nov. de 2026. A primeira que falta é de 3 de mar. de 2025, e a última, de 28 de jun. de 2025.',
      one: 'O período consultado pela importação foi 30 de nov. de 2024 – 30 de nov. de 2026. A que falta é de 3 de mar. de 2025.',
      explained:
        'Se você removeu do Intervals.icu o que falta, aceite: isso é marcado aqui como excluído e sai do Calendário, das cargas e do condicionamento. Se uma atividade voltar ao Intervals.icu, a próxima importação a traz de volta. Se você não removeu, deixe como está: nada muda, e a próxima importação pergunta de novo.',
      acceptMany: 'Aceitar que 12 atividades não existem mais',
      acceptOne: 'Aceitar que 1 atividade não existe mais',
      leave: 'Deixar como está',
      left: 'Nada foi alterado.',
    },
    lede: 'De onde vêm seus treinos. Uma sincronização consulta os dias a partir de duas semanas antes da última, busca os registros do que é novo e calcula os números.',
    connection: 'Conexão',
    standing: {
      Conexão: 'Ativa',
      'Última sincronização': '30 de nov. de 2026, 19:55',
      'Histórico importado': '28 de nov. de 2026, 10:00',
      'Histórico diário de carga': '365 dias',
    },
    nothingStanding: {
      Conexão: 'Inativa',
      'Última sincronização': 'Nunca',
      'Histórico importado': 'Nunca',
      'Histórico diário de carga': '1 dia',
    },
    nothingYet:
      'Ainda não chegou nada. Comece por “Importar histórico”, abaixo: uma sincronização consulta só as duas últimas semanas.',
    found: 'O que a última sincronização encontrou',
    foundFigures: {
      'Atividades novas': '2',
      'Atividades alteradas': '1',
      'Atividades que não estão mais lá': '0',
      'Atividades sem alterações': '31',
      'Dias com dados de bem-estar novos': '1',
      'Dias com dados de bem-estar alterados': '0',
      'Dias com dados de bem-estar sem alterações': '14',
    },
    notes: [
      'Não há nada à espera de ser buscado ou calculado.',
      'O Intervals.icu recusou os dados detalhados de 1 atividade.',
      'O Intervals.icu recusou as voltas de 2 treinos de natação na piscina.',
      '2 atividades foram deixadas de lado como cópias de outras.',
      'A última sincronização consultou os dias a partir de 16 de nov. de 2026.',
      'A última importação do histórico consultou os dias a partir de 28 de nov. de 2024.',
    ],
    otherCounts: [
      '3 atividades aguardam os dados detalhados.',
      'O Intervals.icu recusou os dados detalhados de 4 atividades.',
      'O Intervals.icu recusou as voltas de 1 treino de natação na piscina.',
      '1 atividade foi deixada de lado como cópia de outra.',
    ],
    strava:
      'O Intervals.icu tem atividades que vieram pelo Strava e não podem ser lidas: 3 na última sincronização, 40 na última importação do histórico. Conecte o Garmin e o Zwift diretamente ao Intervals.icu.',
    garmin:
      'O Intervals.icu não repassa mais algumas das suas atividades do Garmin: 1 na última sincronização, 25 na última importação do histórico. O que já está salvo aqui permanece.',
    failedOn:
      'A última tentativa falhou em 29 de nov. de 2026, 06:10. Motivo: /athlete/0/activities: HTTP 503',
    failed:
      'A última tentativa falhou. Motivo: /athlete/0/activities: HTTP 503',
    sync: 'Sincronizar agora',
    syncing: 'Sincronizando…',
    askingSync: 'Consultando no Intervals.icu o que mudou.',
    synced: 'Sincronização feita.',
    left: 'Buscando o que resta. 5 atividades aguardam os dados detalhados. 2 treinos de natação na piscina aguardam as voltas. 1 atividade aguarda o cálculo dos números.',
    syncedNotAll:
      'Sincronização feita, mas não foi possível concluir tudo. Tente de novo mais tarde.',
    syncRestFailed:
      'A sincronização foi feita. Não foi possível concluir o que restava: Intervals.icu: made-up failure.',
    history: 'Histórico',
    about:
      'Uma importação consulta de novo os últimos 24 meses no Intervals.icu. Ela traz o que uma sincronização não alcança, e importar o mesmo histórico duas vezes não altera nada. Ela não marca nada como excluído sem perguntar a você antes.',
    import: 'Importar histórico',
    importing: 'Importando…',
    askingImport: 'Consultando no Intervals.icu os últimos 24 meses.',
    imported: 'Importação feita.',
    many: 'O histórico chegou: 250 atividades novas, 0 alterada, 19 sem alterações e 352 dias com dados de bem-estar novos.',
    one: 'O histórico chegou: 1 atividade nova, 1 alterada, 3 sem alterações, 1 que não está mais lá e 1 dia com dados de bem-estar novos.',
    gone: 'O histórico chegou: 250 atividades novas, 2 alteradas, 19 sem alterações, 4 que não estão mais lá e 352 dias com dados de bem-estar novos.',
    canLeave:
      'Você pode sair desta página. O que já foi buscado fica, e cada sincronização continua com o que está à espera.',
    importedNotAll:
      'Importação feita, mas não foi possível concluir tudo. “Sincronizar agora” continua daí.',
    importRestFailed:
      'Importação feita, mas não foi possível concluir o que restava: Intervals.icu: made-up failure. “Sincronizar agora” continua daí.',
  },
  {
    language: 'es',
    refused: {
      many: 'La última sincronización se rechazó el 29 nov 2026, 06:10. Motivo: Made-up refusal. El período consultado fue 30 nov 2024 – 30 nov 2026. La primera que falta es del 3 mar 2025, y la última, del 28 jun 2025. Mientras falten esas actividades, toda sincronización se rechaza y no trae nada. Usa «Importar historial», más abajo: la importación pregunta antes de aceptar que ya no existen.',
      one: 'La última sincronización se rechazó. Motivo: Made-up refusal. El período consultado fue 30 nov 2024 – 30 nov 2026. La que falta es del 3 mar 2025. Mientras falte esa actividad, toda sincronización se rechaza y no trae nada. Usa «Importar historial», más abajo: la importación pregunta antes de aceptar que ya no existe.',
    },
    question: {
      heading: 'Faltan actividades en Intervals.icu',
      many: 'El período consultado por la importación fue 30 nov 2024 – 30 nov 2026. La primera que falta es del 3 mar 2025, y la última, del 28 jun 2025.',
      one: 'El período consultado por la importación fue 30 nov 2024 – 30 nov 2026. La que falta es del 3 mar 2025.',
      explained:
        'Si quitaste de Intervals.icu lo que falta, acéptalo: se marca aquí como eliminado y sale del Calendario, de las cargas y de la condición física. Si una actividad vuelve a Intervals.icu, la próxima importación la trae de nuevo. Si no lo quitaste, déjalo como está: nada cambia, y la próxima importación vuelve a preguntar.',
      acceptMany: 'Aceptar que 12 actividades ya no existen',
      acceptOne: 'Aceptar que 1 actividad ya no existe',
      leave: 'Dejar como está',
      left: 'No se modificó nada.',
    },
    lede: 'De dónde vienen tus entrenamientos. Una sincronización consulta los días a partir de dos semanas antes de la última, descarga los registros de lo nuevo y calcula los números.',
    connection: 'Conexión',
    standing: {
      Conexión: 'Activa',
      'Última sincronización': '30 nov 2026, 19:55',
      'Historial importado': '28 nov 2026, 10:00',
      'Historial diario de carga': '365 días',
    },
    nothingStanding: {
      Conexión: 'Inactiva',
      'Última sincronización': 'Nunca',
      'Historial importado': 'Nunca',
      'Historial diario de carga': '1 día',
    },
    nothingYet:
      'Aún no ha llegado nada. Empieza por «Importar historial», más abajo: una sincronización consulta solo las dos últimas semanas.',
    found: 'Lo que encontró la última sincronización',
    foundFigures: {
      'Actividades nuevas': '2',
      'Actividades modificadas': '1',
      'Actividades que ya no están allí': '0',
      'Actividades sin cambios': '31',
      'Días con datos de bienestar nuevos': '1',
      'Días con datos de bienestar modificados': '0',
      'Días con datos de bienestar sin cambios': '14',
    },
    notes: [
      'No hay nada pendiente de descargar ni de calcular.',
      'Intervals.icu rechazó los datos detallados de 1 actividad.',
      'Intervals.icu rechazó las vueltas de 2 sesiones de natación en piscina.',
      '2 actividades se dejaron de lado como copias de otras.',
      'La última sincronización consultó los días a partir del 16 nov 2026.',
      'La última importación del historial consultó los días a partir del 28 nov 2024.',
    ],
    otherCounts: [
      '3 actividades esperan sus datos detallados.',
      'Intervals.icu rechazó los datos detallados de 4 actividades.',
      'Intervals.icu rechazó las vueltas de 1 sesión de natación en piscina.',
      '1 actividad se dejó de lado como copia de otra.',
    ],
    strava:
      'Intervals.icu tiene actividades que llegaron a través de Strava y no se pueden leer: 3 en la última sincronización, 40 en la última importación del historial. Conecta Garmin y Zwift directamente a Intervals.icu.',
    garmin:
      'Intervals.icu ya no transmite algunas de tus actividades de Garmin: 1 en la última sincronización, 25 en la última importación del historial. Lo que ya está guardado aquí se queda.',
    failedOn:
      'El último intento falló el 29 nov 2026, 06:10. Motivo: /athlete/0/activities: HTTP 503',
    failed: 'El último intento falló. Motivo: /athlete/0/activities: HTTP 503',
    sync: 'Sincronizar ahora',
    syncing: 'Sincronizando…',
    askingSync: 'Consultando en Intervals.icu qué ha cambiado.',
    synced: 'Sincronización hecha.',
    left: 'Descargando lo que queda. 5 actividades esperan sus datos detallados. 2 sesiones de natación en piscina esperan sus vueltas. 1 actividad espera el cálculo de sus números.',
    syncedNotAll:
      'Sincronización hecha, pero no se pudo terminar todo. Inténtalo de nuevo más tarde.',
    syncRestFailed:
      'La sincronización se hizo. No se pudo terminar lo que quedaba: Intervals.icu: made-up failure.',
    history: 'Historial',
    about:
      'Una importación vuelve a consultar los últimos 24 meses en Intervals.icu. Trae lo que una sincronización no alcanza, e importar el mismo historial dos veces no modifica nada. No marca nada como eliminado sin preguntarte antes.',
    import: 'Importar historial',
    importing: 'Importando…',
    askingImport: 'Consultando en Intervals.icu los últimos 24 meses.',
    imported: 'Importación hecha.',
    many: 'El historial ha llegado: 250 actividades nuevas, 0 modificadas, 19 sin cambios y 352 días con datos de bienestar nuevos.',
    one: 'El historial ha llegado: 1 actividad nueva, 1 modificada, 3 sin cambios, 1 que ya no está allí y 1 día con datos de bienestar nuevos.',
    gone: 'El historial ha llegado: 250 actividades nuevas, 2 modificadas, 19 sin cambios, 4 que ya no están allí y 352 días con datos de bienestar nuevos.',
    canLeave:
      'Puedes salir de esta página. Lo que ya se descargó se queda, y cada sincronización continúa con lo que está pendiente.',
    importedNotAll:
      'Importación hecha, pero no se pudo terminar todo. «Sincronizar ahora» continúa desde ahí.',
    importRestFailed:
      'Importación hecha, pero no se pudo terminar lo que quedaba: Intervals.icu: made-up failure. «Sincronizar ahora» continúa desde ahí.',
  },
] as const

const STATUS = 'GET /api/v1/sync/status'
const RUN = 'POST /api/v1/sync/run'
const BACKFILL = 'POST /api/v1/sync/backfill?months=24'
const STREAMS = 'POST /api/v1/sync/streams'

const MISSING = syncRefusedExample.deletions
const FIRST_DAY = { pt: '3 de mar. de 2025', es: '3 mar 2025' }

type Routes = Parameters<typeof stubBackend>[0]

const status = (changes: Partial<SyncStatus>) => () =>
  Response.json({ ...syncStatusExample, ...changes })

const found = (changes: Partial<Backfill> = {}) =>
  Response.json({ ...syncBackfillExample, ...changes })

/** What is left after a sync or an import, for the routes below. */
const LEFT = { streams_pending: 5, laps_pending: 2, model_pending: 1 }

/** A batch that gets nowhere: Intervals.icu refuses the same again. */
const nowhere = () =>
  Response.json({
    fetched: 0,
    failed: 0,
    pending: 5,
    laps: { fetched: 0, failed: 0, pending: 2 },
    model: { computed: 0, pending: 1 },
  })

const failing = () =>
  Response.json({ detail: 'Intervals.icu: made-up failure' }, { status: 502 })

describe.each(SAID)('the Intervals.icu section in $language', (said) => {
  async function open(routes: Routes = {}) {
    speaking(said.language)
    stubBackend({ ...settingsRoutes(), ...routes })
    renderApp('/settings')
    const region = await screen.findByRole('region', { name: 'Intervals.icu' })
    await within(region).findByRole('group', { name: said.connection })
    return { section: within(region), user: userEvent.setup() }
  }

  it('says how the connection stands and what the last sync found', async () => {
    const { section } = await open({
      [STATUS]: status({ laps_failed: 2 }),
    })

    expect(section.getByText(said.lede)).toBeInTheDocument()
    expect(
      figures(section.getByRole('group', { name: said.connection })),
    ).toEqual(said.standing)
    expect(figures(section.getByRole('group', { name: said.found }))).toEqual(
      said.foundFigures,
    )
    for (const note of said.notes) {
      expect(section.getByText(note)).toBeInTheDocument()
    }
  })

  it('says one where there was many, and many where there was one', async () => {
    const { section } = await open({
      [STATUS]: status({
        streams_pending: 3,
        streams_failed: 4,
        laps_failed: 1,
        duplicates: 1,
      }),
    })

    for (const note of said.otherCounts) {
      expect(section.getByText(note)).toBeInTheDocument()
    }
  })

  it('says that nothing has come in, without a key', async () => {
    const nothing = {
      last_succeeded_at: null,
      last_result: null,
      last_backfill: null,
      daily_load_days: 1,
    }
    const { section } = await open({
      [STATUS]: status({ ...nothing, configured: false }),
    })
    expect(
      figures(section.getByRole('group', { name: said.connection })),
    ).toEqual(said.nothingStanding)
    expect(section.queryByText(said.nothingYet)).toBeNull()
  })

  it('says where to start while nothing has come in', async () => {
    const { section } = await open({
      [STATUS]: status({ last_succeeded_at: null, last_backfill: null }),
    })

    expect(section.getByText(said.nothingYet)).toBeInTheDocument()
  })

  it('says which activities came without data', async () => {
    const { section } = await open({
      [STATUS]: status({
        strava_stubs: { last_sync: 3, last_backfill: 40 },
        garmin_stubs: { last_sync: 1, last_backfill: 25 },
      }),
    })

    expect(section.getByText(said.strava)).toBeInTheDocument()
    expect(section.getByText(said.garmin)).toBeInTheDocument()
  })

  it('says that the last attempt failed, with its day', async () => {
    const last_error = '/athlete/0/activities: HTTP 503'
    const { section } = await open({ [STATUS]: status({ last_error }) })
    expect(section.getByText(said.failedOn)).toBeInTheDocument()
  })

  it('says that the last attempt failed where its day is not known', async () => {
    const { section } = await open({
      [STATUS]: status({
        last_error: '/athlete/0/activities: HTTP 503',
        last_failed_at: null,
      }),
    })

    expect(section.getByText(said.failed)).toBeInTheDocument()
  })

  it.each<['many' | 'one', Partial<SyncStatus>]>([
    ['many', { refused: MISSING }],
    ['one', { refused: { ...MISSING, gone: 1 }, last_failed_at: null }],
  ])('says that the last sync was refused: %s', async (of, changes) => {
    const { section } = await open({
      [STATUS]: status({ last_error: 'Made-up refusal.', ...changes }),
    })

    const day = section.getByRole('link', { name: FIRST_DAY[said.language] })
    expect(day).toHaveAttribute('href', '/calendar?day=2025-03-03')
    expect(day.closest('p')).toHaveTextContent(said.refused[of])
  })

  it.each<['many' | 'one', 'acceptMany' | 'acceptOne', number]>([
    ['many', 'acceptMany', 12],
    ['one', 'acceptOne', 1],
  ])('asks whether what is missing is gone: %s', async (of, accept, gone) => {
    const { section, user } = await open({
      [BACKFILL]: () =>
        Response.json(
          { ...syncRefusedExample, deletions: { ...MISSING, gone } },
          { status: 409 },
        ),
    })

    await user.click(section.getByRole('button', { name: said.import }))
    const question = await section.findByRole('group', {
      name: said.question.heading,
    })
    expect(question).toHaveAccessibleDescription(
      `${syncRefusedExample.detail}.`,
    )
    expect(
      within(question)
        .getByRole('link', { name: FIRST_DAY[said.language] })
        .closest('p'),
    ).toHaveTextContent(said.question[of])
    expect(
      within(question).getByText(said.question.explained),
    ).toBeInTheDocument()
    expect(
      within(question).getByRole('button', { name: said.question[accept] }),
    ).toBeEnabled()

    await user.click(
      within(question).getByRole('button', { name: said.question.leave }),
    )
    expect(section.getByText(said.question.left)).toHaveRole('status')
  })

  it('syncs, and says so', async () => {
    let answer = () => {}
    const { section, user } = await open({
      [RUN]: () =>
        new Promise<Response>((resolve) => {
          answer = () => resolve(Response.json(syncRunExample))
        }),
    })

    await user.click(section.getByRole('button', { name: said.sync }))
    expect(await section.findByText(said.askingSync)).toHaveRole('status')
    expect(section.getByRole('button', { name: said.syncing })).toBeDisabled()

    answer()
    expect(await section.findByText(said.synced)).toHaveRole('status')
  })

  it('says what a sync left, and that not all of it could be finished', async () => {
    let answer = () => {}
    let left = {}
    const { section, user } = await open({
      [STATUS]: () => status(left)(),
      [RUN]: () => {
        left = LEFT
        return Response.json(syncRunExample)
      },
      [STREAMS]: () =>
        new Promise<Response>((resolve) => {
          answer = () => resolve(nowhere())
        }),
    })

    await user.click(section.getByRole('button', { name: said.sync }))
    expect(await section.findByText(said.left)).toHaveRole('status')

    answer()
    expect(await section.findByText(said.syncedNotAll)).toHaveRole('status')
  })

  it('says why what a sync left could not be finished', async () => {
    let left = {}
    const { section, user } = await open({
      [STATUS]: () => status(left)(),
      [RUN]: () => {
        left = LEFT
        return Response.json(syncRunExample)
      },
      [STREAMS]: failing,
      // A server that fails is asked whether it is awake.
      'GET /health': () => Response.json({ status: 'ok' }),
    })

    await user.click(section.getByRole('button', { name: said.sync }))
    expect(await section.findByText(said.syncRestFailed)).toHaveRole('alert')
  })

  it('imports the history, and says what came in', async () => {
    let answer = () => {}
    const { section, user } = await open({
      [BACKFILL]: () =>
        new Promise<Response>((resolve) => {
          answer = () => resolve(found())
        }),
    })

    expect(
      section.getByRole('heading', { level: 3, name: said.history }),
    ).toBeInTheDocument()
    expect(section.getByText(said.about)).toBeInTheDocument()
    await user.click(section.getByRole('button', { name: said.import }))
    expect(await section.findByText(said.askingImport)).toHaveRole('status')
    expect(section.getByRole('button', { name: said.importing })).toBeDisabled()

    answer()
    expect(await section.findByText(said.imported)).toHaveRole('status')
    expect(section.getByText(said.many)).toHaveRole('status')
  })

  it.each<['one' | 'gone', Partial<Backfill>]>([
    [
      'one',
      {
        activities_created: 1,
        activities_updated: 1,
        activities_unchanged: 3,
        activities_deleted: 1,
        wellness_created: 1,
      },
    ],
    ['gone', { activities_updated: 2, activities_deleted: 4 }],
  ])('says what is no longer there after an import: %s', async (of, counts) => {
    const { section, user } = await open({ [BACKFILL]: () => found(counts) })

    await user.click(section.getByRole('button', { name: said.import }))
    expect(await section.findByText(said[of])).toHaveRole('status')
  })

  it('says what an import left, and that Sync now carries on', async () => {
    let answer = () => {}
    let left = {}
    const { section, user } = await open({
      [STATUS]: () => status(left)(),
      [BACKFILL]: () => {
        left = LEFT
        return found()
      },
      [STREAMS]: () =>
        new Promise<Response>((resolve) => {
          answer = () => resolve(nowhere())
        }),
    })

    await user.click(section.getByRole('button', { name: said.import }))
    expect(await section.findByText(said.left)).toHaveRole('status')
    expect(section.getByText(said.canLeave)).toBeInTheDocument()

    answer()
    expect(await section.findByText(said.importedNotAll)).toHaveRole('status')
  })

  it('says why what an import left could not be finished', async () => {
    let left = {}
    const { section, user } = await open({
      [STATUS]: () => status(left)(),
      [BACKFILL]: () => {
        left = LEFT
        return found()
      },
      [STREAMS]: failing,
      // A server that fails is asked whether it is awake.
      'GET /health': () => Response.json({ status: 'ok' }),
    })

    await user.click(section.getByRole('button', { name: said.import }))
    expect(await section.findByText(said.importRestFailed)).toHaveRole('alert')
  })
})
