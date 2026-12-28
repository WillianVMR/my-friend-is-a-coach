import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { expect, it, vi } from 'vitest'
import { createQueryClient } from '../../api/queryClient'
import { coachConversationChangesExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { ChangesDraftCard } from './ChangesDraftCard'

/**
 * The coach's card of changes in Portuguese, as it stands on purpose until the
 * coach's panel is worded: the parts of Planning's preview read their words
 * when they render, so they are Portuguese here too, and what the card says
 * itself is English.
 */
it('shows the parts of a preview in Portuguese under its own English', () => {
  speaking('pt')
  const draft =
    coachConversationChangesExample.messages.at(-1)!.changes_drafts[0]!
  // The first session of the week is deleted too, so that both marks show.
  const [first, ...others] = draft.before.sessions
  render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter>
        <ChangesDraftCard
          conversationId={coachConversationChangesExample.id}
          draft={{
            ...draft,
            before: {
              ...draft.before,
              sessions: [{ ...first!, changed: true }, ...others],
            },
            after: {
              ...draft.after,
              sessions: draft.after.sessions.filter(
                (one) => one.id !== first!.id,
              ),
            },
          }}
          onLeave={vi.fn()}
        />
      </MemoryRouter>
    </QueryClientProvider>,
  )

  const card = within(
    screen.getByRole('article', {
      name: "The coach's change for the week of 18 de jan. de 2027 to 24 de jan. de 2027",
    }),
  )
  expect(card.getByText('Why:')).toBeInTheDocument()
  expect(
    card.getByRole('button', { name: 'Apply this change' }),
  ).toBeInTheDocument()

  const changes = within(
    card.getByRole('region', { name: 'What this changes' }),
  )
  const lines = (side: string) =>
    within(
      within(changes.getByRole('group', { name: 'Treinos' })).getByRole(
        'list',
        { name: side },
      ),
    )
      .getAllByRole('listitem')
      .map((one) => one.textContent)
  expect(lines('Agora')).toEqual([
    'Long intervalsExcluídoterça-feira, 19 de jan.17:301 h 5 minCarga 70,5',
    'Endurance ride indoorsquarta-feira, 20 de jan.17:301 hCarga 42,9',
  ])
  expect(lines('Depois')).toEqual([
    'Endurance ride indoorsAdicionadoAlterado à mãoTravadosexta-feira, 22 de jan.17:1545 minCarga 32,2',
    'Endurance ride indoorsAlterado à mãoTravadoQuebra uma regrasexta-feira, 22 de jan.20:301 hCarga 42,9',
  ])
  expect(
    changes.getByRole('table', {
      name: 'A semana agora e depois da alteração',
    }),
  ).toBeInTheDocument()
  expect(
    changes.getByRole('group', { name: 'Tempo nas zonas' }),
  ).toHaveTextContent('Baixa 93,1%')
  expect(
    changes.getByRole('list', { name: 'Regras quebradas depois da alteração' }),
  ).toBeInTheDocument()
})
