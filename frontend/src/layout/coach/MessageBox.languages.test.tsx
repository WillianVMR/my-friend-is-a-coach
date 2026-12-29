import { screen, within } from '@testing-library/react'
import { createRef } from 'react'
import { describe, expect, it, vi } from 'vitest'
import type { ShownAbout } from '../../api/types'
import { renderPart } from '../../test/coachPart'
import { speaking } from '../../test/language'
import { SentChips } from './AboutChips'
import { MessageBox } from './MessageBox'

/**
 * The message box and the workouts at it, in Portuguese and Spanish. A
 * workout's title is the server's, in English here on purpose. The English is
 * held by `CoachPanel.test.tsx` and `CoachAttach.test.tsx`.
 */

const PLANNED: ShownAbout = {
  kind: 'planned_session',
  id: 'a',
  title: 'Long intervals',
  day: '2026-12-15',
}
const DONE: ShownAbout = {
  kind: 'activity',
  id: 'b',
  title: 'Made-up ride',
  day: '2026-12-01',
}

const SAID = [
  {
    language: 'pt',
    box: 'Mensagem ao treinador',
    send: 'Enviar',
    stop: 'Interromper',
    longest: 'Uma mensagem ao treinador pode ter no máximo 4.000 caracteres.',
    mostAttached: 'Uma mensagem pode se referir a no máximo três treinos.',
    attached: 'Treinos anexados',
    pointedAt: 'Treinos a que a mensagem se refere',
    chips: [
      'Planejado Long intervals 15 de dez. de 2026',
      'Feito Made-up ride 1 de dez. de 2026',
    ],
    remove: ['Remover Long intervals', 'Remover Made-up ride'],
  },
  {
    language: 'es',
    box: 'Mensaje al entrenador',
    send: 'Enviar',
    stop: 'Detener',
    longest:
      'Un mensaje al entrenador puede tener 4000 caracteres como máximo.',
    mostAttached:
      'Un mensaje puede referirse a tres entrenamientos como máximo.',
    attached: 'Entrenamientos adjuntos',
    pointedAt: 'Entrenamientos a los que se refiere el mensaje',
    chips: [
      'Planificado Long intervals 15 dic 2026',
      'Hecho Made-up ride 1 dic 2026',
    ],
    remove: ['Quitar Long intervals', 'Quitar Made-up ride'],
  },
] as const

describe.each(SAID)('the message box in $language', (said) => {
  function open(changes: Partial<Parameters<typeof MessageBox>[0]> = {}) {
    speaking(said.language)
    renderPart(
      <MessageBox
        draft=""
        onType={vi.fn()}
        attached={[]}
        tooMany={false}
        onDetach={vi.fn()}
        running={false}
        stopping={false}
        refusal={null}
        onSend={vi.fn()}
        onStop={vi.fn()}
        boxRef={createRef()}
        {...changes}
      />,
    )
    return screen.getByRole('textbox', { name: said.box })
  }

  it('is named, and its button sends or stops', () => {
    open()
    expect(screen.getByRole('button', { name: said.send })).toBeInTheDocument()
  })

  it('stops while a turn runs', () => {
    open({ running: true })
    expect(screen.getByRole('button', { name: said.stop })).toBeInTheDocument()
  })

  it('says its two limits', () => {
    const box = open({ draft: 'a'.repeat(4_000), tooMany: true })

    expect(box).toHaveAccessibleDescription(
      `${said.longest} ${said.mostAttached}`,
    )
  })

  it('names the workouts attached, and the button that takes each off', () => {
    open({ attached: [PLANNED, DONE] })

    const chips = within(screen.getByRole('list', { name: said.attached }))
    expect(
      chips
        .getAllByRole('listitem')
        .map((one) => one.textContent?.replace('×', '')),
    ).toEqual(said.chips)
    expect(
      chips.getAllByRole('button').map((one) => one.getAttribute('aria-label')),
    ).toEqual(said.remove)
  })

  it('names the workouts of a message sent', () => {
    speaking(said.language)
    renderPart(<SentChips about={[PLANNED, DONE]} onLeave={vi.fn()} />)

    expect(
      within(screen.getByRole('list', { name: said.pointedAt }))
        .getAllByRole('link')
        .map((one) => one.textContent),
    ).toEqual(said.chips)
  })
})
