import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { ShownSessionsDraft } from '../../api/types'
import { stubBackend } from '../../test/backend'
import { paragraphs, renderPart } from '../../test/coachPart'
import { coachConversationSessionsExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { figures } from '../../test/read'
import { serverSays } from '../../test/serverWords'
import { SessionsDraftCard } from './SessionsDraftCard'

/**
 * The card of the coach's sessions in Portuguese and Spanish. The reason, a
 * purpose and a title are as the example has them, in English. The English of
 * the card is held by `SessionsDraftCard.test.tsx`.
 */

const ID = coachConversationSessionsExample.id
const OFFERED: ShownSessionsDraft =
  coachConversationSessionsExample.messages.at(-1)!.sessions_drafts[0]!
const USE = `POST /api/v1/coach/conversations/${ID}/sessions-drafts/${OFFERED.id}/use`
const STALE = 'The week changed since this draft. Ask the coach for a new one'
const WHY =
  'A week of three disciplines with one harder session each and an easy long ride.'

const SAID = [
  {
    language: 'pt',
    heading:
      'Os treinos do treinador para a semana de 14 de dez. de 2026 a 20 de dez. de 2026',
    why: `Motivo: ${WHY}`,
    takesAway: 'Treinos que saem da semana:',
    removed: ['ter., 15 de dez.: Long intervals'],
    makes: 'A semana resultante',
    inNumbers: 'A semana em números',
    figures: {
      'Carga-alvo': '340,0',
      'Carga planejada': '309,8',
      Tempo: '5 h 50 min',
    },
    bySport: 'A semana por esporte',
    sports: {
      Bike: '4 h 1 min, carga 194,8',
      Corrida: '1 h 23 min, carga 77,8',
      Natação: '26 min, carga 37,2',
    },
    days: 'Dias da semana',
    first:
      'ter., 15 de dez.|Over-unders|Pedal18:001 h 1 minCarga 66,9|Treino-chaveEscrito pelo treinador',
    last: 'dom., 20 de dez.|Easy run|Corrida09:0030 minCarga 25,0',
    brick: 'Brick: bike e depois corrida, trecho 1 de 2',
    opens: 'Finalidade e etapas: Over-unders',
    opensReads: 'Finalidade e etapas',
    steps: 'Etapas',
    breaks: 'Regras que esta semana quebra',
    underWay:
      'Esta semana já começou. Os dias que já passaram ficam como estão.',
    use: 'Usar esta semana',
    using: 'Usando…',
    used: 'Esta semana usa estes treinos.',
    see: 'Ver em Planejamento',
    replaced: 'Um rascunho mais recente substituiu este.',
    past: 'A semana mudou desde este rascunho.',
    stale: 'A semana mudou desde este rascunho. Peça um novo ao treinador.',
  },
  {
    language: 'es',
    heading:
      'Las sesiones del entrenador para la semana del 14 dic 2026 al 20 dic 2026',
    why: `Motivo: ${WHY}`,
    takesAway: 'Sesiones que salen de la semana:',
    removed: ['mar, 15 dic: Long intervals'],
    makes: 'La semana resultante',
    inNumbers: 'La semana en números',
    figures: {
      'Carga objetivo': '340,0',
      'Carga planificada': '309,8',
      Tiempo: '5 h 50 min',
    },
    bySport: 'La semana por deporte',
    sports: {
      Bici: '4 h 1 min, carga 194,8',
      Carrera: '1 h 23 min, carga 77,8',
      Natación: '26 min, carga 37,2',
    },
    days: 'Días de la semana',
    first:
      'mar, 15 dic|Over-unders|Bici18:001 h 1 minCarga 66,9|Sesión claveEscrita por el entrenador',
    last: 'dom, 20 dic|Easy run|Carrera09:0030 minCarga 25,0',
    brick: 'Brick: bici y luego carrera, segmento 1 de 2',
    opens: 'Finalidad y pasos: Over-unders',
    opensReads: 'Finalidad y pasos',
    steps: 'Pasos',
    breaks: 'Reglas que incumple esta semana',
    underWay:
      'Esta semana ya empezó. Los días que ya pasaron se quedan como están.',
    use: 'Usar esta semana',
    using: 'Usando…',
    used: 'Esta semana usa estas sesiones.',
    see: 'Ver en Planificación',
    replaced: 'Un borrador más reciente reemplazó a este.',
    past: 'La semana cambió desde este borrador.',
    stale:
      'La semana cambió desde este borrador. Pide uno nuevo al entrenador.',
  },
] as const

describe.each(SAID)('the card of sessions in $language', (said) => {
  const card = (draft: ShownSessionsDraft) => (
    <SessionsDraftCard conversationId={ID} draft={draft} onLeave={vi.fn()} />
  )
  function open(draft: ShownSessionsDraft = OFFERED) {
    speaking(said.language)
    const { change } = renderPart(card(draft))
    const article = screen.getByRole('article', { name: said.heading })
    return { article, inside: within(article), change }
  }
  const days = (inside: ReturnType<typeof open>['inside']) =>
    Array.from(inside.getByRole('list', { name: said.days }).children)

  it('says why, what it takes away, the week with its sums, and the rules it breaks', () => {
    const { article, inside } = open()

    expect(paragraphs(article)).toContain(said.why)
    expect(paragraphs(article)).not.toContain(said.underWay)
    expect(
      Array.from(
        inside.getByRole('list', { name: said.takesAway }).children,
      ).map((one) => one.textContent),
    ).toEqual(said.removed)
    expect(
      inside.getByRole('heading', { level: 4, name: said.makes }),
    ).toBeInTheDocument()
    expect(
      figures(inside.getByRole('group', { name: said.inNumbers })),
    ).toEqual(said.figures)
    expect(figures(inside.getByRole('group', { name: said.bySport }))).toEqual(
      said.sports,
    )
    const shown = days(inside).map((day) => paragraphs(day).join('|'))
    expect(shown.at(0)).toBe(said.first)
    expect(shown.at(-1)).toBe(said.last)
    expect(inside.getByRole('list', { name: said.breaks })).toBeInTheDocument()
    expect(inside.getByRole('button', { name: said.use })).toBeEnabled()
  })

  it('opens a written session, and says the leg of a brick', async () => {
    const user = userEvent.setup()
    const [first, ...others] = OFFERED.sessions
    const { inside } = open({
      ...OFFERED,
      sessions: [
        { ...first!, brick_kind: 'bike_run', brick_leg: 1, brick_legs: 2 },
        ...others,
      ],
    })
    expect(inside.getByText(said.brick)).toBeInTheDocument()

    const opens = inside.getByRole('button', { name: said.opens })
    // What is seen beside the title stops before it.
    expect(opens.firstChild).toHaveTextContent(said.opensReads)
    await user.click(opens)

    expect(inside.getByRole('list', { name: said.steps })).toBeInTheDocument()
  })

  it('says of a week under way that the days that passed stay', () => {
    const { inside } = open({ ...OFFERED, under_way: true })

    expect(inside.getByText(said.underWay)).toBeInTheDocument()
  })

  it('says it is using the draft', async () => {
    const user = userEvent.setup()
    stubBackend({ [USE]: () => new Promise<Response>(() => {}) })
    const { inside } = open()

    await user.click(inside.getByRole('button', { name: said.use }))

    expect(inside.getByRole('button', { name: said.using })).toBeDisabled()
  })

  it('says where a draft stands once it is not offered', () => {
    const { inside, change } = open({ ...OFFERED, standing: 'used' })
    expect(inside.getByText(said.used)).toBeInTheDocument()
    expect(inside.getByRole('link', { name: said.see })).toBeInTheDocument()

    for (const standing of ['replaced', 'past'] as const) {
      change(card({ ...OFFERED, standing }))
      expect(inside.getByText(said[standing])).toBeInTheDocument()
      expect(inside.queryByRole('button', { name: said.use })).toBeNull()
    }
  })

  it.each([
    ['past', STALE, 'stale'],
    ['replaced', 'A newer draft replaced this one', 'replaced'],
  ] as const)(
    'says once that it is %s when the server refuses with that',
    async (standing, refused, sentence) => {
      const user = userEvent.setup()
      stubBackend({
        [USE]: () =>
          Response.json(
            { detail: serverSays(refused, said.language) },
            { status: 409 },
          ),
      })
      const { article, inside, change } = open()
      await user.click(inside.getByRole('button', { name: said.use }))
      expect(await inside.findByRole('alert')).toHaveTextContent(said[sentence])

      change(card({ ...OFFERED, standing }))

      // The longer refusal stands for the card's sentence; the same one goes.
      const says = paragraphs(article).filter((one) =>
        one.startsWith(said[standing]),
      )
      expect(says).toEqual([said[sentence]])
    },
  )
})
