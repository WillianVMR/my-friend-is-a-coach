import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { TurnEnding } from '../../api/coach'
import type { ShownMessage, TurnEnded } from '../../api/types'
import { paragraphs, renderPart } from '../../test/coachPart'
import { speaking } from '../../test/language'
import { serverSays } from '../../test/serverWords'
import { Messages } from './Messages'

/**
 * What stands around the messages of a conversation in Portuguese and Spanish,
 * and each way a turn ends. What the athlete and the coach wrote is shown as
 * it is, in English here on purpose. The English of the rest is held by
 * `CoachPanel.test.tsx`.
 */

const ASKED = 'Why is the long ride on Sunday?'
const REPLIED = 'Sunday is your long ride.'
const CLIENT = 'made-up'

const MESSAGE: ShownMessage = {
  id: 'athlete',
  role: 'athlete',
  text: ASKED,
  about: [],
  tools: [],
  unsupported_numbers: [],
  client_id: CLIENT,
  ended: { end: 'end', sentence: null },
  drafts: [],
  sessions_drafts: [],
  changes_drafts: [],
}

const SAID = [
  {
    language: 'pt',
    you: 'Você:',
    theCoach: 'O treinador:',
    read: 'O que o treinador leu',
    tools: ['Lendo sua semana', 'Lendo seu plano'],
    one: 'O aplicativo não forneceu este número: 8,5. Confira-o antes de confiar nele.',
    many: 'O aplicativo não forneceu estes números: 8,5; 240. Confira-os antes de confiar neles.',
    tryAgain: 'Tentar de novo',
    stopped: 'Você interrompeu o treinador.',
    lengthLimit:
      'A resposta atingiu o limite de tamanho. Peça ao treinador para continuar.',
    declined: 'O modelo se recusou a responder a isso.',
    wait: 'O limite de solicitações do provedor do modelo foi atingido. Tente de novo em 1 minuto.',
    cut: 'A resposta foi interrompida antes de terminar.',
  },
  {
    language: 'es',
    you: 'Tú:',
    theCoach: 'El entrenador:',
    read: 'Lo que leyó el entrenador',
    tools: ['Leyendo tu semana', 'Leyendo tu plan'],
    one: 'La aplicación no proporcionó este número: 8,5. Compruébalo antes de confiar en él.',
    many: 'La aplicación no proporcionó estos números: 8,5; 240. Compruébalos antes de confiar en ellos.',
    tryAgain: 'Intentar de nuevo',
    stopped: 'Detuviste al entrenador.',
    lengthLimit:
      'La respuesta alcanzó su límite de longitud. Pide al entrenador que continúe.',
    declined: 'El modelo se negó a responder a esto.',
    wait: 'Se alcanzó el límite de solicitudes del proveedor del modelo. Inténtalo de nuevo en 1 minuto.',
    cut: 'La respuesta se interrumpió antes de terminar.',
  },
] as const

describe.each(SAID)('a conversation in $language', (said) => {
  const says = (english: string) => serverSays(english, said.language)
  function open({
    ended = MESSAGE.ended,
    unsupported = [],
    ending = null,
  }: {
    ended?: TurnEnded | null
    unsupported?: string[]
    ending?: TurnEnding | null
  } = {}) {
    speaking(said.language)
    return renderPart(
      <Messages
        conversationId="made-up"
        messages={[
          { ...MESSAGE, ended },
          {
            ...MESSAGE,
            id: 'coach',
            role: 'coach',
            text: REPLIED,
            tools: ['Reading your week', 'Reading your plan'].map(says),
            unsupported_numbers: unsupported,
            client_id: null,
            ended: null,
          },
        ]}
        live={null}
        liveAbout={[]}
        notice={
          ending === null
            ? null
            : { conversationId: 'made-up', clientId: CLIENT, ending }
        }
        onTryAgain={vi.fn()}
        onLeave={vi.fn()}
      />,
    ).container
  }

  it('says whose each message is and what the coach read, and leaves the messages as written', () => {
    const container = open()

    expect(screen.getByText(said.you).parentElement).toHaveTextContent(
      `${said.you} ${ASKED}`,
    )
    expect(screen.getByText(said.theCoach)).toBeInTheDocument()
    expect(paragraphs(container)).toEqual([REPLIED])
    expect(
      within(screen.getByRole('list', { name: said.read }))
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual(said.tools)
  })

  it.each([
    ['one', ['8,5']],
    ['many', ['8,5', '240']],
  ] as const)('warns of %s of its numbers', (count, unsupported) => {
    const container = open({ unsupported: [...unsupported] })

    expect(paragraphs(container)).toEqual([REPLIED, said[count]])
  })

  it('says a stored end in the server’s sentence', () => {
    const container = open({
      ended: { end: 'stopped', sentence: says('You stopped the coach.') },
    })

    expect(paragraphs(container)).toEqual([REPLIED, said.stopped])
    expect(screen.queryByRole('button')).toBeNull()
  })

  it.each<[keyof typeof said, () => TurnEnding]>([
    [
      'lengthLimit',
      () => ({
        how: 'stopped',
        data: {
          reason: 'max_tokens',
          detail: says(
            'The reply reached its length limit. Ask the coach to go on.',
          ),
        },
      }),
    ],
    [
      'declined',
      () => ({
        how: 'error',
        data: {
          kind: 'refused',
          detail: says('The model declined to answer this'),
          retry_after_seconds: null,
        },
      }),
    ],
    [
      'wait',
      () => ({
        how: 'error',
        data: {
          kind: 'rate_limited',
          detail: says("The model provider's rate limit was reached"),
          retry_after_seconds: 45,
        },
      }),
    ],
    ['cut', () => ({ how: 'cut' })],
  ])(
    'says how an unfinished turn ended (%s), and offers it again',
    (key, ending) => {
      const container = open({ ended: null, ending: ending() })

      expect(paragraphs(container)).toEqual([REPLIED, said[key]])
      expect(
        screen.getByRole('button', { name: said.tryAgain }),
      ).toBeInTheDocument()
    },
  )
})
