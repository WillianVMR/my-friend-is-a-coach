import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import serverWords from '../../../mock/words.json'
import type {
  OutsideSession,
  PublishRun,
  PublishStatus,
} from '../../api/publish'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import { nothingToOfferRoutes } from '../../test/editOptions'
import {
  planExample,
  planWeeksExample,
  publishCheckExample,
  publishRunExample,
  publishStatusExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { figures } from '../../test/read'
import { renderApp } from '../../test/render'
import { noReportRoutes } from '../../test/report'
import { publishWords } from './publishWords'

/**
 * The Publish block in Portuguese and Spanish, from the made-up examples with
 * some of them changed. Titles, names and the server's sentences are as the
 * stubbed server sends them, in English.
 */

const SAID = [
  {
    language: 'pt',
    sends:
      '“Publicar” envia os treinos de 25 de nov. de 2026 a 8 de dez. de 2026 para o seu calendário do Intervals.icu.',
    wouldDo: 'O que “Publicar” faria',
    counts: {
      'A enviar': '3',
      'Alterados, a enviar de novo': '1',
      'Já enviados': '4',
      'Eventos a remover': '2',
    },
    whyRemoved:
      'Os eventos a remover são os de uma semana que foi gerada de novo e os de treinos pulados ou excluídos.',
    lastPublished: 'Última publicação em 24 de nov. de 2026, 21:15.',
    lastLookedAt:
      'Última verificação do Intervals.icu em 24 de nov. de 2026, 21:15.',
    neverLookedAt:
      'Ainda não foi verificado se há edições externas no Intervals.icu.',
    turnedOff: 'A publicação está desativada neste serviço.',
    nothingToSend: 'Não há nada a enviar.',
    raceDays: 'Dias de prova',
    race: 'Made-up Bay Half, dom., 13 de jun. de 2027',
    legs: [
      'A natação: já enviada',
      'A bike: alterada, a enviar de novo',
      'A corrida: a enviar',
    ],
    legRemoved: 'A natação: a remover do Intervals.icu',
    legCannot: 'A bike: Made up, this leg cannot be sent.',
    ran: 'Publicado: 3 treinos enviados, 1 alterado e enviado de novo, 2 eventos removidos.',
    legsRan:
      'Dias de prova: 1 trecho enviado, 1 alterado e enviado de novo, 0 removido, 1 já enviado.',
    ranTurned:
      'Publicado: 1 treino enviado, 2 alterados e enviados de novo, 1 evento removido.',
    legsRanTurned:
      'Dias de prova: 2 trechos enviados, 2 alterados e enviados de novo, 3 removidos, 2 já enviados, 2 não podem ser enviados.',
    notLookedAfter:
      'Depois da publicação, não foi possível verificar edições externas no Intervals.icu.',
    check: 'Verificar se há edições externas',
    lookedFound: '5 treinos verificados: 2 editados fora.',
    lookedOne: '1 treino verificado: 1 editado fora.',
    lookedNone: '5 treinos verificados: nenhum foi editado fora.',
    lookedOneNone: '1 treino verificado: não foi editado fora.',
    nothingToLookAt: 'Não havia nada a verificar.',
    editedOutside: 'Editados fora',
    acknowledged: 'Marcados como vistos',
    outsideWarning: 'qua., 9 de dez. de 2026, 18:00 · Long intervals',
    outsideAcknowledged: 'sex., 27 de nov. de 2026, 18:00 · Endurance',
  },
  {
    language: 'es',
    sends:
      '«Publicar» envía las sesiones del 25 nov 2026 al 8 dic 2026 a tu calendario de Intervals.icu.',
    wouldDo: 'Lo que haría «Publicar»',
    counts: {
      'Por enviar': '3',
      'Modificadas, por enviar de nuevo': '1',
      'Ya enviadas': '4',
      'Eventos por quitar': '2',
    },
    whyRemoved:
      'Los eventos por quitar son los de una semana que se generó de nuevo y los de sesiones omitidas o eliminadas.',
    lastPublished: 'Última publicación el 24 nov 2026, 21:15.',
    lastLookedAt: 'Última comprobación de Intervals.icu el 24 nov 2026, 21:15.',
    neverLookedAt:
      'Aún no se ha comprobado si hay ediciones externas en Intervals.icu.',
    turnedOff: 'La publicación está desactivada en este servicio.',
    nothingToSend: 'No hay nada que enviar.',
    raceDays: 'Días de las pruebas',
    race: 'Made-up Bay Half, dom, 13 jun 2027',
    legs: [
      'La natación: ya enviada',
      'La bici: modificada, por enviar de nuevo',
      'La carrera a pie: por enviar',
    ],
    legRemoved: 'La natación: por quitar de Intervals.icu',
    legCannot: 'La bici: Made up, this leg cannot be sent.',
    ran: 'Publicado: 3 sesiones enviadas, 1 modificada y enviada de nuevo, 2 eventos quitados.',
    legsRan:
      'Días de las pruebas: 1 segmento enviado, 1 modificado y enviado de nuevo, 0 quitados, 1 ya enviado.',
    ranTurned:
      'Publicado: 1 sesión enviada, 2 modificadas y enviadas de nuevo, 1 evento quitado.',
    legsRanTurned:
      'Días de las pruebas: 2 segmentos enviados, 2 modificados y enviados de nuevo, 3 quitados, 2 ya enviados, 2 no se pueden enviar.',
    notLookedAfter:
      'Después de la publicación no se pudo comprobar si había ediciones externas en Intervals.icu.',
    check: 'Comprobar si hay ediciones externas',
    lookedFound: '5 sesiones comprobadas: 2 editadas fuera.',
    lookedOne: '1 sesión comprobada: 1 editada fuera.',
    lookedNone: '5 sesiones comprobadas: ninguna se editó fuera.',
    lookedOneNone: '1 sesión comprobada: no se editó fuera.',
    nothingToLookAt: 'No había nada que comprobar.',
    editedOutside: 'Editadas fuera',
    acknowledged: 'Marcadas como vistas',
    outsideWarning: 'mié, 9 dic 2026, 18:00 · Long intervals',
    outsideAcknowledged: 'vie, 27 nov 2026, 18:00 · Endurance',
  },
] as const

/** The block's name and its button's, the same word in both languages. */
const PUBLISH = 'Publicar'

/** Made up: an event changed there, not answered. */
const CHANGED: OutsideSession = {
  id: '01938a2e-7c00-7000-8000-000000000001',
  day: '2026-12-09',
  start: '18:00',
  title: 'Long intervals',
  sport: 'bike',
  kind: 'differs',
  fields: ['start', 'text'],
  answer: null,
}

const NONE_OF_LEGS: Partial<PublishRun> = {
  race_legs_created: 0,
  race_legs_updated: 0,
  race_legs_removed: 0,
  race_legs_unchanged: 0,
  race_legs_cannot: 0,
}

describe.each(SAID)('Publish in $language', (said) => {
  /** Planning open on a status with some of its fields changed; the block, once it is read. */
  async function open(
    changes: Partial<PublishStatus> = {},
    routes: Record<string, () => Response> = {},
  ): Promise<HTMLElement> {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      'GET /api/v1/plan': () => Response.json(planExample),
      'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13': () =>
        Response.json({ weeks: [planWeeksExample.weeks[0]!] }),
      'GET /api/v1/publish/status': () =>
        Response.json({ ...publishStatusExample, ...changes }),
      ...nothingToOfferRoutes,
      ...noReportRoutes,
      ...routes,
    })
    renderApp('/planning')
    const block = await screen.findByRole('region', { name: PUBLISH })
    await within(block).findByRole('group', { name: said.wouldDo })
    return block
  }

  /** What the block says after its button is pressed. */
  async function pressed(block: HTMLElement, button: string) {
    const user = userEvent.setup()
    await user.click(within(block).getByRole('button', { name: button }))
    const status = within(block).getByRole('status')
    await waitFor(() => expect(status).not.toBeEmptyDOMElement())
    return status
  }

  const publish = async (answer: Partial<PublishRun>) => {
    const block = await open(
      {},
      {
        'POST /api/v1/publish/run': () =>
          Response.json({ ...publishRunExample, ...answer }),
      },
    )
    return pressed(block, PUBLISH)
  }

  it('says what a publish would do, by its counts and its days', async () => {
    const block = await open()

    expect(within(block).getByText(said.sends)).toBeInTheDocument()
    expect(
      figures(within(block).getByRole('group', { name: said.wouldDo })),
    ).toEqual(said.counts)
    expect(within(block).getByText(said.whyRemoved)).toBeInTheDocument()
    expect(within(block).getByText(said.lastPublished)).toBeInTheDocument()
    expect(within(block).getByText(said.lastLookedAt)).toBeInTheDocument()
    expect(within(block).getByRole('button', { name: PUBLISH })).toBeEnabled()
  })

  it('says that there is nothing to send, and that nothing was looked at yet', async () => {
    const block = await open({ pending: false, checked_at: null })

    expect(within(block).getByText(said.nothingToSend)).toBeInTheDocument()
    expect(within(block).getByText(said.neverLookedAt)).toBeInTheDocument()
  })

  it('says that publishing is turned off', async () => {
    const block = await open({ writes_allowed: false })

    expect(within(block).getByText(said.turnedOff)).toBeInTheDocument()
  })

  it('names a race by its link and its day, and each leg by its sport', async () => {
    const block = await open()

    const days = within(block).getByRole('list', { name: said.raceDays })
    const race = within(days).getByRole('listitem', { name: said.race })
    expect(
      within(race).getByRole('link', { name: 'Made-up Bay Half' }),
    ).toBeInTheDocument()
    expect(
      within(race)
        .getAllByRole('listitem')
        .map((leg) => leg.textContent),
    ).toEqual(said.legs)
  })

  it('says a leg to remove, and the server’s sentence for one that cannot be sent', async () => {
    const [swim, bike] = publishStatusExample.race_legs
    const block = await open({
      race_legs: [
        { ...swim!, action: 'remove' },
        {
          ...bike!,
          action: 'cannot',
          cannot_sentence: 'Made up, this leg cannot be sent.',
        },
      ],
    })

    expect(within(block).getByText(said.legRemoved)).toBeInTheDocument()
    expect(within(block).getByText(said.legCannot)).toBeInTheDocument()
  })

  it('says what a publish did, each count with the words that agree with it', async () => {
    const status = await publish({})

    expect(status.firstChild).toHaveTextContent(said.ran)
    expect(status.lastChild).toHaveTextContent(said.legsRan)
  })

  it('turns the words with the counts', async () => {
    const status = await publish({
      created: 1,
      updated: 2,
      removed: 1,
      race_legs_created: 2,
      race_legs_updated: 2,
      race_legs_removed: 3,
      race_legs_unchanged: 2,
      race_legs_cannot: 2,
    })

    expect(status.firstChild).toHaveTextContent(said.ranTurned)
    expect(status.lastChild).toHaveTextContent(said.legsRanTurned)
  })

  it('says when the calendar could not be looked at after a publish', async () => {
    const status = await publish({
      ...NONE_OF_LEGS,
      looked: false,
      look_failed: true,
    })

    expect(status).toHaveTextContent(said.ran)
    expect(screen.getByText(said.notLookedAfter)).toBeInTheDocument()
  })

  it.each([
    [said.lookedFound, publishCheckExample],
    [
      said.lookedOne,
      { looked: true, sessions: 1, edited_outside: 1, warning: 1 },
    ],
    [said.lookedNone, { ...publishCheckExample, edited_outside: 0 }],
    [
      said.lookedOneNone,
      { looked: true, sessions: 1, edited_outside: 0, warning: 0 },
    ],
    [
      said.nothingToLookAt,
      { looked: false, sessions: 0, edited_outside: 0, warning: 0 },
    ],
  ])(
    'says what the check for outside edits found: %s',
    async (found, answer) => {
      const block = await open(
        {},
        { 'POST /api/v1/publish/check': () => Response.json(answer) },
      )

      expect(await pressed(block, said.check)).toHaveTextContent(found)
    },
  )

  it('lists the sessions edited outside by their day, those acknowledged apart', async () => {
    const block = await open({
      outside: [CHANGED, ...publishStatusExample.outside],
    })

    expect(
      within(
        within(block).getByRole('list', { name: said.editedOutside }),
      ).getByRole('listitem', { name: said.outsideWarning }),
    ).toBeInTheDocument()
    expect(
      within(
        within(block).getByRole('list', { name: said.acknowledged }),
      ).getByRole('listitem', { name: said.outsideAcknowledged }),
    ).toBeInTheDocument()
  })
})

/**
 * The server refuses a publish in the words the block says by itself, less
 * the last stop. `words.json` is the server's own export of its sentences.
 */
it.each(['en', 'pt', 'es'] as const)(
  'says that publishing is turned off as the server does, in %s',
  (language) => {
    const refusal = serverWords.find(
      (one) => one.en === 'Publishing is turned off on this service',
    )

    expect(
      refusal,
      'mock/words.json does not hold the refusal: export the words again',
    ).toBeDefined()
    expect(publishWords[language].turnedOff).toBe(`${refusal![language]}.`)
  },
)
