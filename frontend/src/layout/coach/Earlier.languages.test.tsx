import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { stubBackend } from '../../test/backend'
import { renderPart } from '../../test/coachPart'
import { speaking } from '../../test/language'
import { serverSays } from '../../test/serverWords'
import { Earlier } from './Earlier'

/**
 * The earlier conversations in Portuguese and Spanish. A title is what the
 * athlete wrote, shown as it is. The English is held by `CoachPanel.test.tsx`.
 */

const TITLE = 'How hard is Tuesday?'
const RUNNING = 'The coach is still answering in this conversation'

const SAID = [
  {
    language: 'pt',
    heading: 'Conversas anteriores',
    row: `${TITLE} 20 de nov. de 2026`,
    delete: ['Excluir', `Excluir ${TITLE}`],
    question: `Excluir “${TITLE}”? Não é possível desfazer.`,
    deleteIt: 'Excluir',
    keepIt: 'Manter',
    refused: 'O treinador ainda está respondendo nesta conversa.',
  },
  {
    language: 'es',
    heading: 'Conversaciones anteriores',
    row: `${TITLE} 20 nov 2026`,
    delete: ['Eliminar', `Eliminar ${TITLE}`],
    question: `¿Eliminar «${TITLE}»? No se puede deshacer.`,
    deleteIt: 'Eliminar',
    keepIt: 'Conservar',
    refused: 'El entrenador todavía está respondiendo en esta conversación.',
  },
] as const

describe.each(SAID)('the earlier conversations in $language', (said) => {
  it('are listed, and one is deleted only after its question', async () => {
    const user = userEvent.setup()
    speaking(said.language)
    stubBackend({
      'DELETE /api/v1/coach/conversations/b': () =>
        Response.json(
          { detail: serverSays(RUNNING, said.language) },
          { status: 409 },
        ),
    })
    renderPart(
      <Earlier
        conversations={[
          {
            id: 'b',
            title: TITLE,
            started_at: '2026-11-20T18:00:00Z',
            athlete_messages: 1,
          },
        ]}
        onOpen={vi.fn()}
        onDeleted={vi.fn()}
      />,
    )

    const region = within(screen.getByRole('region', { name: said.heading }))
    expect(region.getByRole('button', { name: said.row })).toBeInTheDocument()
    const [reads, name] = said.delete
    const button = region.getByRole('button', { name })
    expect(button).toHaveTextContent(reads)
    await user.click(button)

    const question = within(region.getByRole('group', { name: said.question }))
    expect(
      question.getByRole('button', { name: said.keepIt }),
    ).toBeInTheDocument()
    await user.click(question.getByRole('button', { name: said.deleteIt }))

    expect(await question.findByRole('alert')).toHaveTextContent(said.refused)
  })
})
