import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { ShownDraft } from '../../api/types'
import { stubBackend } from '../../test/backend'
import { paragraphs, renderPart } from '../../test/coachPart'
import { coachConversationExample, planExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { figures } from '../../test/read'
import { serverSays } from '../../test/serverWords'
import { DraftCard } from './DraftCard'

/**
 * The card of the coach's brief in Portuguese and Spanish. The reason is the
 * coach's and a title the server's, so both are as the example has them, in
 * English. The English of the card is held by `DraftCard.test.tsx`.
 */

const ID = coachConversationExample.id
const OFFERED: ShownDraft = coachConversationExample.messages.at(-1)!.drafts[0]!
const GENERATE = `POST /api/v1/coach/conversations/${ID}/drafts/${OFFERED.id}/generate`
const WHY =
  'A lighter week before a made-up trip, with the long intervals kept.'

/** A week of three sports with a brick, one it left out, and a brief that set a few parts. */
const MANY: ShownDraft = {
  ...OFFERED,
  brief: {
    ...OFFERED.brief,
    load: 412.5,
    days: [{ day: 'tue', sports: ['bike', 'swim'] }],
    keys: [{ template: 'long', name: 'Long intervals', level: null }],
  },
  week: {
    ...OFFERED.week,
    set_by: 'brief',
    by_sport: [
      { sport: 'bike', planned_seconds: 2700, load: 1, share: 0.5 },
      { sport: 'run', planned_seconds: 4500, load: 2.25, share: 0.5 },
    ],
    left_out: [
      { day: '2026-12-19', kind: 'bike_run', sentence: 'Made-up reason.' },
    ],
    sessions: [
      {
        ...OFFERED.week.sessions[1]!,
        title: 'Run off the bike',
        sport: 'run',
        brick_kind: 'bike_run',
        brick_leg: 2,
        brick_legs: 2,
      },
    ],
  },
}

const SAID = [
  {
    language: 'pt',
    heading:
      'As orientações do treinador para a semana de 14 de dez. de 2026 a 20 de dez. de 2026',
    brief: 'As orientações',
    lines: ['Treinos-chave: Long intervals, nível 2'],
    notSet: 'Sem definir: carga, esportes por dia e pedal longo.',
    why: `Motivo: ${WHY}`,
    makes: 'A semana resultante',
    inNumbers: 'A semana em números',
    figures: {
      'Carga-alvo': '149,5',
      'Carga-alvo definida por': 'Progressão do plano',
      'Carga planejada': '147,0',
      Tempo: '2 h 30 min',
    },
    days: 'Dias da semana',
    sessions: [
      'ter., 15 de dez.Long intervals06:001 h 15 minCarga 93,3Treino-chave',
      'sáb., 19 de dez.Endurance ride outdoors07:001 h 15 minCarga 53,6',
    ],
    manyLines: [
      'Carga: 412,5',
      'Esportes por dia: terça-feira, bike e natação',
      'Treinos-chave: Long intervals',
    ],
    manyNotSet:
      'Sem definir: divisão por esporte, bricks, pedal longo e corrida longa.',
    setByBrief: 'Orientações desta semana',
    brick:
      'sáb., 19 de dez.Run off the bikeCorridaBrick: bike e depois corrida, trecho 2 de 207:001 h 15 minCarga 53,6',
    leftOut:
      'O brick de sábado (bike e depois corrida) não está nesta semana. Made-up reason.',
    generate: 'Gerar esta semana',
    sending: 'Gerando…',
    question:
      'Substituir a semana de 14 de dez. de 2026 a 20 de dez. de 2026? A semana que está planejada agora continua registrada e deixa de ser mostrada.',
    replaceIt: 'Substituir a semana',
    keepIt: 'Manter a semana',
    generated: 'Esta semana está planejada com estas orientações.',
    see: 'Ver em Planejamento',
    replaced: 'Um rascunho mais recente substituiu este.',
    past: '“Gerar” não cria mais esta semana.',
  },
  {
    language: 'es',
    heading:
      'Las indicaciones del entrenador para la semana del 14 dic 2026 al 20 dic 2026',
    brief: 'Las indicaciones',
    lines: ['Sesiones clave: Long intervals, nivel 2'],
    notSet: 'Sin definir: carga, deportes por día y salida larga en bici.',
    why: `Motivo: ${WHY}`,
    makes: 'La semana resultante',
    inNumbers: 'La semana en números',
    figures: {
      'Carga objetivo': '149,5',
      'Carga objetivo definida por': 'Progresión del plan',
      'Carga planificada': '147,0',
      Tiempo: '2 h 30 min',
    },
    days: 'Días de la semana',
    sessions: [
      'mar, 15 dicLong intervals06:001 h 15 minCarga 93,3Sesión clave',
      'sáb, 19 dicEndurance ride outdoors07:001 h 15 minCarga 53,6',
    ],
    manyLines: [
      'Carga: 412,5',
      'Deportes por día: martes, bici y natación',
      'Sesiones clave: Long intervals',
    ],
    manyNotSet:
      'Sin definir: reparto por deporte, bricks, salida larga en bici y rodaje largo.',
    setByBrief: 'Indicaciones de esta semana',
    brick:
      'sáb, 19 dicRun off the bikeCarreraBrick: bici y luego carrera, segmento 2 de 207:001 h 15 minCarga 53,6',
    leftOut:
      'El brick del sábado (bici y luego carrera) no está en esta semana. Made-up reason.',
    generate: 'Generar esta semana',
    sending: 'Generando…',
    question:
      '¿Reemplazar la semana del 14 dic 2026 al 20 dic 2026? La semana que está planificada ahora sigue registrada y deja de mostrarse.',
    replaceIt: 'Reemplazar la semana',
    keepIt: 'Mantener la semana',
    generated: 'Esta semana está planificada con estas indicaciones.',
    see: 'Ver en Planificación',
    replaced: 'Un borrador más reciente reemplazó a este.',
    past: '«Generar» ya no crea esta semana.',
  },
] as const

describe.each(SAID)('the card of a brief in $language', (said) => {
  const card = (draft: ShownDraft) => (
    <DraftCard conversationId={ID} draft={draft} onLeave={vi.fn()} />
  )
  function open(draft: ShownDraft) {
    speaking(said.language)
    const { change } = renderPart(card(draft))
    const article = screen.getByRole('article', { name: said.heading })
    return { article, inside: within(article), change }
  }
  const items = (list: HTMLElement) =>
    Array.from(list.children).map((one) => one.textContent)

  it('says the brief, what it does not set, why, and the week it makes', () => {
    const { article, inside } = open(OFFERED)

    expect(items(inside.getByRole('list', { name: said.brief }))).toEqual(
      said.lines,
    )
    expect(paragraphs(article)).toEqual(
      expect.arrayContaining([said.notSet, said.why]),
    )
    expect(
      inside.getByRole('heading', { level: 4, name: said.makes }),
    ).toBeInTheDocument()
    expect(
      figures(inside.getByRole('group', { name: said.inNumbers })),
    ).toEqual(said.figures)
    expect(items(inside.getByRole('list', { name: said.days }))).toEqual(
      said.sessions,
    )
    expect(inside.getByRole('button', { name: said.generate })).toBeEnabled()
  })

  it('names the sports, a brick and one left out of a week of several', () => {
    const { article, inside } = open(MANY)

    expect(items(inside.getByRole('list', { name: said.brief }))).toEqual(
      said.manyLines,
    )
    expect(paragraphs(article)).toEqual(
      expect.arrayContaining([said.manyNotSet, said.leftOut]),
    )
    expect(
      Object.values(
        figures(inside.getByRole('group', { name: said.inNumbers })),
      ),
    ).toContain(said.setByBrief)
    expect(items(inside.getByRole('list', { name: said.days }))).toEqual([
      said.brick,
    ])
  })

  it('asks before it replaces a week, and says it is generating', async () => {
    const user = userEvent.setup()
    stubBackend({ [GENERATE]: () => new Promise<Response>(() => {}) })
    const { inside } = open({ ...OFFERED, planned: true })

    await user.click(inside.getByRole('button', { name: said.generate }))
    const question = within(inside.getByRole('group', { name: said.question }))
    expect(
      question.getByRole('button', { name: said.keepIt }),
    ).toBeInTheDocument()
    await user.click(question.getByRole('button', { name: said.replaceIt }))

    expect(inside.getByRole('button', { name: said.sending })).toBeDisabled()
  })

  it('says where a draft stands once it is not offered', () => {
    const { article, inside, change } = open({
      ...OFFERED,
      standing: 'generated',
    })
    expect(paragraphs(article)).toEqual(
      expect.arrayContaining([said.generated, said.see]),
    )
    expect(inside.getByRole('link', { name: said.see })).toHaveAttribute(
      'href',
      '/planning',
    )
    for (const standing of ['replaced', 'past'] as const) {
      change(card({ ...OFFERED, standing }))
      expect(inside.getByText(said[standing])).toBeInTheDocument()
      expect(inside.queryByRole('button')).toBeNull()
    }
  })

  it('says once that a newer draft replaced it when the server refuses with that', async () => {
    const user = userEvent.setup()
    const calls = stubBackend({
      [GENERATE]: () =>
        Response.json(
          {
            detail: serverSays(
              'A newer draft replaced this one',
              said.language,
            ),
          },
          { status: 409 },
        ),
    })
    const { inside, change } = open(OFFERED)

    await user.click(inside.getByRole('button', { name: said.generate }))
    expect(await inside.findByRole('alert')).toHaveTextContent(said.replaced)
    expect(calls).toHaveLength(1)

    change(card({ ...OFFERED, standing: 'replaced' }))
    await waitFor(() => expect(inside.queryByRole('alert')).toBeNull())
    expect(inside.getAllByText(said.replaced)).toHaveLength(1)
  })

  it('takes the plan it is answered', async () => {
    const user = userEvent.setup()
    stubBackend({ [GENERATE]: () => Response.json(planExample) })
    const { inside } = open(OFFERED)

    await user.click(inside.getByRole('button', { name: said.generate }))

    expect(
      await inside.findByRole('button', { name: said.generate }),
    ).toBeEnabled()
    expect(inside.queryByRole('alert')).toBeNull()
  })
})
