import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ConversationDetail } from '../src/api/types.ts'
import { mockBackend } from './backend.ts'
import { DRAFT_IT } from './draftIt.ts'

/**
 * The mock's coach in the language a page speaks: what a turn's stream says is
 * the server's, in words, and the reply the model's, as it is.
 */

type Handler = (request: object, response: object, next: () => void) => void
let handler: Handler

beforeAll(() => {
  const { configureServer } = mockBackend()
  const server = {
    middlewares: { use: (given: Handler) => (handler = given) },
  }
  ;(configureServer as unknown as (server: object) => void)(server)
})
// `setup.ts` puts the real clock back after each test.
beforeEach(() => vi.useFakeTimers())

/** What the mock answers in `language`, once its answer ended. */
async function ask(
  path: string,
  language: string,
  sent?: unknown,
): Promise<string> {
  const headers = {
    referer: 'http://localhost:5174/calendar',
    'accept-language': language,
  }
  let body = ''
  let ended = false
  const request = {
    method: 'POST',
    url: path,
    headers,
    setEncoding: () => {},
    on: (event: string, tell: (chunk?: string) => void) => {
      if (event !== 'data') tell()
      else if (sent !== undefined) tell(JSON.stringify(sent))
    },
  }
  handler(
    request,
    {
      req: request,
      statusCode: 0,
      setHeader: () => {},
      writeHead: () => {},
      on: () => {},
      write: (text: string) => (body += text),
      end: (text = '') => {
        body += text
        ended = true
      },
    },
    () => {},
  )
  for (let tries = 0; !ended && tries < 500; tries += 1) {
    await vi.advanceTimersByTimeAsync(200)
  }
  expect(ended).toBe(true)
  return body
}

/** The data of each event of a turn asked with `text`, by the event's name. */
async function turnOf(text: string, language: string) {
  const { id } = JSON.parse(
    await ask('/api/v1/coach/conversations', language),
  ) as ConversationDetail
  const stream = await ask(
    `/api/v1/coach/conversations/${id}/messages`,
    language,
    { text, client_id: `made-up ${text} ${language}` },
  )
  const events = [...stream.matchAll(/^event: (.*)\ndata: (.*)$/gm)].map(
    ([, event, data]) => ({
      event,
      data: JSON.parse(data!) as Record<string, unknown>,
    }),
  )
  return (name: string) =>
    events.filter(({ event }) => event === name).map(({ data }) => data)
}

describe('a turn of the coach', () => {
  it.each(['en', 'pt', 'es'] as const)(
    'drafts a brief for the message Planning gives the box in %s',
    async (language) => {
      const of = await turnOf(DRAFT_IT[language], language)

      expect(of('tool')).toHaveLength(2)
      expect(
        of('text')
          .map(({ text }) => String(text))
          .join(''),
      ).toMatch(/Here is a draft that keeps what the week holds/)
    },
  )

  it.each([
    ['en', 'Reading your week'],
    ['pt', 'Lendo sua semana'],
    ['es', 'Leyendo tu semana'],
  ])(
    'says in %s what a tool reads, and never words the reply',
    async (language, label) => {
      const of = await turnOf('bold', language)

      expect(of('tool')).toEqual([{ label }])
      const reply = of('text')
        .map(({ text }) => String(text))
        .join('')
      expect(reply).toMatch(/^\*\*This week\*\*/)
      expect(of('done')).toHaveLength(1)
    },
  )

  it.each([
    [
      'en',
      'The reply reached its length limit. Ask the coach to go on.',
      "The model provider's rate limit was reached",
    ],
    [
      'pt',
      'A resposta atingiu o limite de tamanho. Peça ao treinador para continuar.',
      'O limite de solicitações do provedor do modelo foi atingido',
    ],
    [
      'es',
      'La respuesta alcanzó su límite de longitud. Pide al entrenador que continúe.',
      'Se alcanzó el límite de solicitudes del proveedor del modelo',
    ],
  ])('says in %s how it stopped or failed', async (language, limit, busy) => {
    expect((await turnOf('limit', language))('stopped')).toEqual([
      { reason: 'max_tokens', detail: limit },
    ])
    expect((await turnOf('busy', language))('error')).toEqual([
      { kind: 'rate_limited', detail: busy, retry_after_seconds: 45 },
    ])
  })
})
