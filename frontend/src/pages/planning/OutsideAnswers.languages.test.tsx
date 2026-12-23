import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { createQueryClient } from '../../api/queryClient'
import type { DriftAnswer } from '../../api/publish'
import { speaking } from '../../test/language'
import { OutsideAnswers } from './OutsideAnswers'

/** A made-up session edited outside, with the answer given so far. */
const show = (answer: DriftAnswer | null) =>
  render(
    <QueryClientProvider client={createQueryClient()}>
      <OutsideAnswers
        id="01938a2e-7c00-7000-8000-000000000001"
        outside={{ kind: 'differs', fields: ['start', 'text'], answer }}
        takesAnswer
        returnFocus={vi.fn()}
      />
    </QueryClientProvider>,
  )

describe.each([
  {
    language: 'pt',
    found:
      'O evento deste treino no Intervals.icu foi alterado lá: o dia ou o início e o texto do treino.',
    overwrite: 'Sobrescrever na próxima publicação',
    acknowledge: 'Marcar como visto',
    overwritten: 'Nossa versão é enviada na próxima publicação.',
    acknowledged: 'Você marcou isto como visto.',
  },
  {
    language: 'es',
    found:
      'El evento de esta sesión en Intervals.icu se modificó allí: el día o el inicio y el texto del entrenamiento.',
    overwrite: 'Sobrescribir en la próxima publicación',
    acknowledge: 'Marcar como visto',
    overwritten: 'Nuestra versión se envía en la próxima publicación.',
    acknowledged: 'Marcaste esto como visto.',
  },
] as const)('a session edited outside in $language', (said) => {
  it('says what was found and offers both answers', () => {
    speaking(said.language)
    show(null)

    expect(screen.getByText(said.found)).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: said.overwrite }),
    ).toHaveAccessibleDescription(said.found)
    expect(
      screen.getByRole('button', { name: said.acknowledge }),
    ).toHaveAccessibleDescription(said.found)
  })

  it.each([
    ['overwrite', said.overwritten, said.acknowledge],
    ['acknowledged', said.acknowledged, said.overwrite],
  ] as const)(
    'says the answer %s was given, and offers the other',
    (answer, given, other) => {
      speaking(said.language)
      show(answer)

      expect(screen.getByText(given)).toBeInTheDocument()
      expect(
        screen.getAllByRole('button').map((button) => button.textContent),
      ).toEqual([other])
    },
  )
})
