import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { ShownChangesDraft } from '../../api/types'
import { stubBackend } from '../../test/backend'
import { paragraphs, renderPart } from '../../test/coachPart'
import { coachConversationChangesExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { serverSays } from '../../test/serverWords'
import { ChangesDraftCard } from './ChangesDraftCard'

/**
 * The card of the coach's change in Portuguese and Spanish: its own words, and
 * the parts of Planning's preview under them. The reason and a title are as
 * the example has them, in English. The English of the card is held by
 * `ChangesDraftCard.test.tsx`.
 */

const ID = coachConversationChangesExample.id
const OFFERED: ShownChangesDraft =
  coachConversationChangesExample.messages.at(-1)!.changes_drafts[0]!
const APPLY = `POST /api/v1/coach/conversations/${ID}/changes-drafts/${OFFERED.id}/use`
const STALE = 'The week changed since this draft. Ask the coach for a new one'
const WHY =
  'Friday evening is free this week, so the easy ride moves there and a short one goes before it.'

const SAID = [
  {
    language: 'pt',
    heading:
      'A alteração proposta pelo treinador para a semana de 18 de jan. de 2027 a 24 de jan. de 2027',
    why: `Motivo: ${WHY}`,
    changes: 'O que esta alteração muda',
    sessions: 'Treinos',
    now: 'Agora',
    before: [
      'Long intervalsExcluídoterça-feira, 19 de jan.17:301 h 5 minCarga 70,5',
      'Endurance ride indoorsquarta-feira, 20 de jan.17:301 hCarga 42,9',
    ],
    then: 'Depois',
    after: [
      'Endurance ride indoorsAdicionadoAlterado à mãoTravadosexta-feira, 22 de jan.17:1545 minCarga 32,2',
      'Endurance ride indoorsAlterado à mãoTravadoQuebra uma regrasexta-feira, 22 de jan.20:301 hCarga 42,9',
    ],
    table: 'A semana agora e depois da alteração',
    zones: 'Tempo nas zonas',
    low: 'Baixa 93,1%',
    breaks: 'Regras quebradas depois da alteração',
    underWay:
      'Esta semana já começou. Os dias que já passaram ficam como estão.',
    apply: 'Aplicar esta alteração',
    applying: 'Aplicando…',
    used: 'Esta semana tem esta alteração.',
    see: 'Ver em Planejamento',
    replaced: 'Um rascunho mais recente substituiu este.',
    past: 'A semana mudou desde este rascunho.',
    stale: 'A semana mudou desde este rascunho. Peça um novo ao treinador.',
  },
  {
    language: 'es',
    heading:
      'El cambio propuesto por el entrenador para la semana del 18 ene 2027 al 24 ene 2027',
    why: `Motivo: ${WHY}`,
    changes: 'Lo que modifica este cambio',
    sessions: 'Sesiones',
    now: 'Ahora',
    before: [
      'Long intervalsEliminadamartes, 19 ene17:301 h 5 minCarga 70,5',
      'Endurance ride indoorsmiércoles, 20 ene17:301 hCarga 42,9',
    ],
    then: 'Después',
    after: [
      'Endurance ride indoorsAñadidaModificada a manoBloqueadaviernes, 22 ene17:1545 minCarga 32,2',
      'Endurance ride indoorsModificada a manoBloqueadaIncumple una reglaviernes, 22 ene20:301 hCarga 42,9',
    ],
    table: 'La semana ahora y después del cambio',
    zones: 'Tiempo en las zonas',
    low: 'Baja 93,1',
    breaks: 'Reglas incumplidas después del cambio',
    underWay:
      'Esta semana ya empezó. Los días que ya pasaron se quedan como están.',
    apply: 'Aplicar este cambio',
    applying: 'Aplicando…',
    used: 'Esta semana tiene este cambio.',
    see: 'Ver en Planificación',
    replaced: 'Un borrador más reciente reemplazó a este.',
    past: 'La semana cambió desde este borrador.',
    stale:
      'La semana cambió desde este borrador. Pide uno nuevo al entrenador.',
  },
] as const

describe.each(SAID)('the card of a change in $language', (said) => {
  const card = (draft: ShownChangesDraft) => (
    <ChangesDraftCard conversationId={ID} draft={draft} onLeave={vi.fn()} />
  )
  function open(draft: ShownChangesDraft = OFFERED) {
    speaking(said.language)
    const { change } = renderPart(card(draft))
    const article = screen.getByRole('article', { name: said.heading })
    return { article, inside: within(article), change }
  }

  it('says why, the sessions before and after with their marks, the week, the zones and the rules', () => {
    // The first session of the week is deleted too, so that both marks show.
    const [first, ...others] = OFFERED.before.sessions
    const { article, inside } = open({
      ...OFFERED,
      before: {
        ...OFFERED.before,
        sessions: [{ ...first!, changed: true }, ...others],
      },
      after: {
        ...OFFERED.after,
        sessions: OFFERED.after.sessions.filter((one) => one.id !== first!.id),
      },
    })

    expect(paragraphs(article)).toContain(said.why)
    expect(inside.getByRole('button', { name: said.apply })).toBeEnabled()
    const changes = within(inside.getByRole('region', { name: said.changes }))
    const lines = (side: string) =>
      within(
        within(changes.getByRole('group', { name: said.sessions })).getByRole(
          'list',
          { name: side },
        ),
      )
        .getAllByRole('listitem')
        .map((one) => one.textContent)
    expect(lines(said.now)).toEqual(said.before)
    expect(lines(said.then)).toEqual(said.after)
    expect(changes.getByRole('table', { name: said.table })).toBeInTheDocument()
    expect(changes.getByRole('group', { name: said.zones })).toHaveTextContent(
      said.low,
    )
    expect(changes.getByRole('list', { name: said.breaks })).toBeInTheDocument()
  })

  it('says of a week under way that the days that passed stay', () => {
    const { inside } = open({ ...OFFERED, under_way: true })

    expect(inside.getByText(said.underWay)).toBeInTheDocument()
  })

  it('says it is applying the change', async () => {
    const user = userEvent.setup()
    stubBackend({ [APPLY]: () => new Promise<Response>(() => {}) })
    const { inside } = open()

    await user.click(inside.getByRole('button', { name: said.apply }))

    expect(inside.getByRole('button', { name: said.applying })).toBeDisabled()
  })

  it('says where a draft stands once it is not offered', () => {
    const { inside, change } = open({ ...OFFERED, standing: 'used' })
    expect(inside.getByText(said.used)).toBeInTheDocument()
    expect(inside.getByRole('link', { name: said.see })).toBeInTheDocument()

    for (const standing of ['replaced', 'past'] as const) {
      change(card({ ...OFFERED, standing }))
      expect(inside.getByText(said[standing])).toBeInTheDocument()
      expect(inside.queryByRole('button', { name: said.apply })).toBeNull()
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
        [APPLY]: () =>
          Response.json(
            { detail: serverSays(refused, said.language) },
            { status: 409 },
          ),
      })
      const { article, inside, change } = open()
      await user.click(inside.getByRole('button', { name: said.apply }))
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
