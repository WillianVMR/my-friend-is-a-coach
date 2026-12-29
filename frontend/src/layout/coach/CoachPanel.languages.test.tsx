import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import {
  held,
  loggedIn,
  stubBackend,
  type StreamPart,
} from '../../test/backend'
import { itIs } from '../../test/clock'
import { coachNotConnected } from '../../test/coach'
import { calendarExample, coachExample } from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { serverSays } from '../../test/serverWords'
import type { ConversationDetail } from '../../api/types'

/**
 * The coach's panel in Portuguese and Spanish: around a conversation, and
 * while a turn runs. Its parts have a test of their own each. The reply, the
 * message and the title are shown as written, in English here on purpose. The
 * English is held by `CoachPanel.test.tsx`.
 */

const ID = '019b0000-0000-7000-8000-0000000000a1'
const ONE = `GET /api/v1/coach/conversations/${ID}`
const TURN = `POST /api/v1/coach/conversations/${ID}/messages`
const LIST = 'GET /api/v1/coach/conversations'
const START = 'POST /api/v1/coach/conversations'
const QUESTION = 'Why is the long ride on Sunday?'
const REPLY = 'Sunday is your long ride.'

const EMPTY: ConversationDetail = {
  id: ID,
  title: QUESTION,
  started_at: '2026-11-25T08:30:00Z',
  provider: 'anthropic',
  model: 'claude-opus-5-5',
  tokens: {
    input_tokens: 0,
    output_tokens: 0,
    cache_read_tokens: 0,
    cache_write_tokens: 0,
  },
  messages: [],
}
const LISTED = {
  id: ID,
  title: QUESTION,
  started_at: EMPTY.started_at,
  athlete_messages: 1,
}

const SAID = [
  {
    language: 'pt',
    coach: 'Treinador',
    panel: 'Painel do treinador',
    close: 'Fechar',
    newConversation: 'Nova conversa',
    earlier: 'Conversas anteriores',
    intro:
      'Pergunte ao treinador sobre seus treinos, seu plano ou o método. Ele lê e explica, e pode fazer um rascunho das orientações de uma semana, para você gerar a semana. Ele não altera nada por conta própria.',
    notConnected: 'O treinador não está conectado.',
    see: 'Ver a seção Treinador em Configurações',
    box: 'Mensagem ao treinador',
    send: 'Enviar',
    stop: 'Interromper',
    thinking: 'O treinador está pensando',
    reading: 'Lendo sua semana',
    stopping: 'Interrompendo',
    ceiling: 'O limite de mensagens ao treinador para hoje foi atingido.',
    cut: 'A resposta foi interrompida antes de terminar.',
  },
  {
    language: 'es',
    coach: 'Entrenador',
    panel: 'Panel del entrenador',
    close: 'Cerrar',
    newConversation: 'Nueva conversación',
    earlier: 'Conversaciones anteriores',
    intro:
      'Pregunta al entrenador sobre tus entrenamientos, tu plan o el método. Lee y explica, y puede hacer un borrador de las indicaciones de una semana, para que generes la semana. No modifica nada por su cuenta.',
    notConnected: 'El entrenador no está conectado.',
    see: 'Ver la sección Entrenador en Configuración',
    box: 'Mensaje al entrenador',
    send: 'Enviar',
    stop: 'Detener',
    thinking: 'El entrenador está pensando',
    reading: 'Leyendo tu semana',
    stopping: 'Deteniendo la respuesta',
    ceiling: 'Se alcanzó el límite de mensajes al entrenador para hoy.',
    cut: 'La respuesta se interrumpió antes de terminar.',
  },
] as const

beforeEach(() => itIs('2026-11-26'))

describe.each(SAID)('the coach’s panel in $language', (said) => {
  async function open(routes: Parameters<typeof stubBackend>[0]) {
    const user = userEvent.setup()
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30': () =>
        Response.json(calendarExample),
      'GET /api/v1/coach': () => Response.json(coachExample),
      ...routes,
    })
    renderApp('/calendar')
    await user.click(await screen.findByRole('button', { name: said.coach }))
    const panel = screen.getByRole('region', { name: said.panel })
    return { user, panel, inside: within(panel) }
  }

  it('says the coach is not connected, and leads to its section', async () => {
    const { inside } = await open({
      'GET /api/v1/coach': () => Response.json(coachNotConnected),
    })

    expect(await inside.findByText(said.notConnected)).toBeInTheDocument()
    expect(
      inside.getByRole('heading', { level: 2, name: said.coach }),
    ).toBeInTheDocument()
    expect(inside.getByRole('button', { name: said.close })).toBeInTheDocument()
    expect(inside.getByRole('link', { name: said.see })).toHaveAttribute(
      'href',
      '/settings#coach',
    )
  })

  it('says what the coach is for over the earlier conversations', async () => {
    const { user, inside } = await open({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => Response.json(EMPTY),
    })

    await user.click(
      await inside.findByRole('button', { name: said.newConversation }),
    )

    expect(inside.getByText(said.intro)).toBeInTheDocument()
    expect(
      inside.getByRole('region', { name: said.earlier }),
    ).toBeInTheDocument()
  })

  it('says it thinks, what a tool reads, and that it is stopping', async () => {
    const turn = held()
    const { user, inside } = await open({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => Response.json(EMPTY),
      [TURN]: turn.handler,
    })
    await user.type(
      await inside.findByRole('textbox', { name: said.box }),
      QUESTION,
    )
    await user.click(inside.getByRole('button', { name: said.send }))

    expect(inside.getByRole('status')).toHaveTextContent(said.thinking)

    const read: StreamPart = {
      event: 'tool',
      data: { label: serverSays('Reading your week', said.language) },
    }
    act(() => turn.send(read, { event: 'text', data: { text: REPLY } }))
    expect(await inside.findByText(REPLY)).toBeInTheDocument()
    expect(inside.getByText(said.reading)).toBeInTheDocument()

    await user.click(inside.getByRole('button', { name: said.stop }))
    expect(inside.getByRole('status')).toHaveTextContent(said.stopping)
  })

  it('says a refusal under the box, in the server’s words', async () => {
    const { user, inside } = await open({
      [LIST]: () => Response.json({ conversations: [] }),
      [START]: () =>
        Response.json(
          {
            detail: serverSays(
              "The coach's limit of turns for today is reached",
              said.language,
            ),
          },
          { status: 409 },
        ),
    })
    const box = await inside.findByRole('textbox', { name: said.box })
    await user.type(box, QUESTION)
    await user.click(inside.getByRole('button', { name: said.send }))

    expect(await inside.findByRole('alert')).toHaveTextContent(said.ceiling)
    expect(box).toHaveValue(QUESTION)
  })

  it('says under the box how a turn ended that the server holds nothing of', async () => {
    const turn = held()
    const { user, inside } = await open({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => Response.json(EMPTY),
      [TURN]: turn.handler,
    })
    const box = await inside.findByRole('textbox', { name: said.box })
    await user.type(box, QUESTION)
    await user.click(inside.getByRole('button', { name: said.send }))
    act(() => turn.end())

    expect(await inside.findByRole('alert')).toHaveTextContent(said.cut)
    await waitFor(() => expect(box).toHaveValue(QUESTION))
  })
})
