import { vi } from 'vitest'
import type { CoachEvent, SessionStatus } from '../api/types'

/** What a handler is told of the request it answers. */
export interface Asked {
  /** The request's own signal: a response that streams ends when it aborts. */
  signal: AbortSignal | null
  /** The language it asked for (`Accept-Language`). */
  language: string | null
  /** What it sent. */
  body: unknown
}

type Handler = (asked?: Asked) => Response | Promise<Response>

export interface RecordedCall {
  method: string
  path: string
  body: unknown
}

/**
 * Replace `fetch` with a fake backend for one test.
 *
 * `routes` maps "METHOD /path" to a handler. A request to any other route
 * fails the test (see `takeUnexpectedRequests`), so the frontend cannot
 * quietly call something unexpected.
 */
export function stubBackend(routes: Record<string, Handler>): RecordedCall[] {
  const calls: RecordedCall[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      // As the browser's: a request already aborted never leaves.
      if (init?.signal?.aborted) throw aborted()
      const method = init?.method ?? 'GET'
      const path = String(input)
      // A file goes as it is; everything else is JSON.
      const body: unknown =
        init?.body instanceof Blob
          ? init.body
          : init?.body
            ? JSON.parse(String(init.body))
            : undefined
      calls.push({ method, path, body })
      const handler = routes[`${method} ${path}`]
      if (!handler) {
        unexpected.push(`${method} ${path}`)
        throw new Error(`Unexpected request: ${method} ${path}`)
      }
      return handler({
        signal: init?.signal ?? null,
        language: new Headers(init?.headers).get('Accept-Language'),
        body,
      })
    }),
  )
  return calls
}

const unexpected: string[] = []

/**
 * The requests no test had a route for, since this was last asked.
 *
 * The application catches a failed request and shows a message, so the error
 * thrown above would go unseen. `setup.ts` asks after every test and fails the
 * one that made such a request.
 */
export function takeUnexpectedRequests(): string[] {
  return unexpected.splice(0)
}

/** The session of the account called `name`. */
export const loggedInAs =
  (name: string): Handler =>
  () =>
    Response.json({ authenticated: true, name } satisfies SessionStatus)

export const loggedIn: Handler = loggedInAs('owner')

export const loggedOut: Handler = () =>
  Response.json({ detail: 'Not logged in' }, { status: 401 })

export const noContent: Handler = () => new Response(null, { status: 204 })

/** What `fetch` throws, and a body being read rejects with, once its request is aborted. */
function aborted(): DOMException {
  return new DOMException('The operation was aborted.', 'AbortError')
}

/**
 * A piece of a turn's stream: an event, a keep-alive comment, or text written
 * as it is (to make what the server never sends, or an event cut short).
 */
export type StreamPart = CoachEvent | 'keep-alive' | { raw: string }

/** A part written as the server writes it (`encode` in `app/api/coach.py`). */
export function written(part: StreamPart): string {
  if (part === 'keep-alive') return ': keep-alive\n\n'
  if ('raw' in part) return part.raw
  return `event: ${part.event}\ndata: ${JSON.stringify(part.data)}\n\n`
}

const STREAM_HEADERS = {
  'Content-Type': 'text/event-stream; charset=utf-8',
  'Cache-Control': 'no-store',
}

/**
 * The answer of a turn: `parts`, written as the server writes them, in one
 * body that ends after the last. Leave out the last event to make a stream
 * that was cut. `cutAt` splits the body into chunks at those byte offsets,
 * each delivered by itself, so a boundary can fall anywhere.
 */
export function streamed(
  parts: StreamPart[],
  { cutAt = [] }: { cutAt?: number[] } = {},
): Handler {
  return () => {
    const whole = new TextEncoder().encode(parts.map(written).join(''))
    const bounds = [0, ...cutAt, whole.length]
    const chunks = bounds
      .slice(1)
      .map((end, index) => whole.slice(bounds[index], end))
    let next = 0
    const body = new ReadableStream<Uint8Array>({
      pull(controller) {
        const chunk = chunks[next++]
        if (chunk === undefined) controller.close()
        else controller.enqueue(chunk)
      },
    })
    return new Response(body, { status: 200, headers: STREAM_HEADERS })
  }
}

/** A turn's stream the test writes as it goes, from `held()`. */
export interface HeldStream {
  /** Answers the turn's request with a stream that stays open. */
  handler: Handler
  /** Write parts now. */
  send: (...parts: StreamPart[]) => void
  /** End the stream, with or without a last event. */
  end: () => void
  /** Fail the connection, as a host that cuts it. */
  fail: () => void
  /** True once the request was aborted. */
  readonly abortedByTheCaller: boolean
}

/**
 * A turn's stream that stays open until the test writes to it, ends it, or the
 * request is aborted (Stop). An abort fails the body being read, as the
 * browser does. One request at a time.
 */
export function held(): HeldStream {
  let controller: ReadableStreamDefaultController<Uint8Array> | null = null
  let closed = false
  let abortedByTheCaller = false
  const encoder = new TextEncoder()
  return {
    handler: (asked) => {
      const signal = asked?.signal ?? null
      const body = new ReadableStream<Uint8Array>({
        start(opened) {
          controller = opened
        },
      })
      signal?.addEventListener('abort', () => {
        abortedByTheCaller = true
        if (!closed) {
          closed = true
          controller?.error(aborted())
        }
      })
      return new Response(body, { status: 200, headers: STREAM_HEADERS })
    },
    send: (...parts) => {
      if (controller === null) throw new Error('The turn was not asked yet')
      if (closed) return
      controller.enqueue(encoder.encode(parts.map(written).join('')))
    },
    end: () => {
      if (closed) return
      closed = true
      controller?.close()
    },
    fail: () => {
      if (closed) return
      closed = true
      controller?.error(new TypeError('network error'))
    },
    get abortedByTheCaller() {
      return abortedByTheCaller
    },
  }
}
