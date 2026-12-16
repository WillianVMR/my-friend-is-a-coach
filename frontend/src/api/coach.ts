import { useQuery, type QueryClient } from '@tanstack/react-query'
import { EventStreamParser } from './eventStream'
import { ApiError, getJson, NetworkError, postJson, request } from './http'
import { askPlanAgain, showGenerated } from './plan'
import type {
  CoachDoneEvent,
  CoachErrorEvent,
  CoachSaid,
  CoachStatus,
  CoachStoppedEvent,
  CoachTextEvent,
  CoachToolEvent,
  ConversationDetail,
  Conversations,
  DraftGenerated,
  Plan,
} from './types'
import { whenAwake } from './wake'

/**
 * The coach (spec 15, 16): whether it is connected, the conversations, and a
 * turn, whose answer is a stream of server-sent events.
 *
 * The coach reads and explains, and it can draft a week's brief, which the
 * athlete generates from the draft's card (step C3 of the coach); it changes
 * nothing itself. Every number it may say is checked on the server. This
 * module shows nothing and judges nothing: whether the day's ceiling is
 * reached, for one, is the server's to say, as an error of a turn, and where
 * a draft stands is the server's too, worked out at each read.
 */

export type { CoachStatus, ConversationDetail, Conversations } from './types'

/** Where the coach's status is kept, once read. */
export const coachKey = ['coach'] as const

/** Where the list of conversations is kept, once read. */
export const conversationsKey = ['coach', 'conversations'] as const

/** Where one conversation is kept, once read. */
export const conversationKey = (id: string) =>
  ['coach', 'conversation', id] as const

const conversationPath = (id: string) =>
  `/api/v1/coach/conversations/${encodeURIComponent(id)}`

export function useCoachStatus() {
  return useQuery({
    queryKey: coachKey,
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<CoachStatus>('/api/v1/coach'), signal),
  })
}

/** The conversations, newest first, asked for only while `enabled`. */
export function useConversations(enabled = true) {
  return useQuery({
    queryKey: conversationsKey,
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<Conversations>('/api/v1/coach/conversations'),
        signal,
      ),
    enabled,
  })
}

/** One conversation's messages, asked for only while `enabled`. */
export function useConversation(id: string, enabled = true) {
  return useQuery({
    queryKey: conversationKey(id),
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<ConversationDetail>(conversationPath(id)),
        signal,
      ),
    enabled,
  })
}

/**
 * Start a conversation. Sent once: two would start two, so a sleeping server
 * is not waited for. The answer is kept as the conversation read, and the list
 * is asked for again, whatever came of it.
 */
export async function startConversation(
  client: QueryClient,
): Promise<ConversationDetail> {
  try {
    const started = await postJson<ConversationDetail>(
      '/api/v1/coach/conversations',
    )
    client.setQueryData(conversationKey(started.id), started)
    return started
  } finally {
    void client.invalidateQueries({ queryKey: conversationsKey })
  }
}

/**
 * Delete a conversation. Sent once, like a start. From then on it is not
 * found: what was kept of it is dropped, and the list is asked for again,
 * whatever came of it.
 */
export async function deleteConversation(
  client: QueryClient,
  id: string,
): Promise<void> {
  try {
    await request('DELETE', conversationPath(id))
    client.removeQueries({ queryKey: conversationKey(id), exact: true })
  } finally {
    void client.invalidateQueries({ queryKey: conversationsKey })
  }
}

/**
 * After a turn, however it ended: the conversation as stored, the turns of the
 * day in the status, and the list (a conversation is listed from its first
 * message on) are asked for again. The promise settles once the conversation
 * shown has its answer, whatever it was.
 */
export function askAgainAfterTurn(
  client: QueryClient,
  id: string,
): Promise<void> {
  void client.invalidateQueries({ queryKey: coachKey, exact: true })
  void client.invalidateQueries({ queryKey: conversationsKey })
  return client.invalidateQueries({ queryKey: conversationKey(id) })
}

/**
 * Generate the week of the coach's draft `draftId` in a conversation (step C3
 * of the coach). The body says only whether to replace a week already
 * planned: the server reads the brief and the reason from the stored draft,
 * and Generate judges them anew, with its own refusals. It answers the plan
 * as it then stands, as Planning's Generate does.
 *
 * The same request again answers the plan it stored and writes nothing, so it
 * is safe to send again, and a sleeping server is waited for (spec 5.4).
 *
 * Answered, the plan is shown as Planning's Generate shows it
 * (`showGenerated`), which has every conversation read asked for again too,
 * so the draft's standing is the server's. Refused, whatever the status, the
 * plan and the conversation are asked for again, since the refusal may say
 * the week or the draft has moved on. The error is thrown for `explain`.
 */
export async function generateFromDraft(
  client: QueryClient,
  conversationId: string,
  draftId: string,
  replace: boolean,
): Promise<Plan> {
  const said: DraftGenerated = { replace }
  const path = `${conversationPath(conversationId)}/drafts/${encodeURIComponent(draftId)}/generate`
  try {
    const now = await whenAwake(() => postJson<Plan>(path, said))
    showGenerated(client, now)
    return now
  } catch (error) {
    // Not after no answer at all: asking again could only turn the screens
    // into their error state, as Planning's Generate holds.
    if (error instanceof ApiError) {
      askPlanAgain(client)
      void client.invalidateQueries({
        queryKey: conversationKey(conversationId),
        exact: true,
      })
    }
    throw error
  }
}

/**
 * Use the coach's draft of a week's sessions `draftId` in a conversation
 * (step C4 of the coach). No body: the server reads the sessions to take away
 * and to add from the stored draft, applies them as one change of the week,
 * which Undo and the History know, generating the week first when it is not
 * made, and answers the plan as it then stands, as Generate does.
 *
 * The same request again answers the plan as it stands and writes nothing:
 * a draft already used is not used twice. So it is safe to send again, and a
 * sleeping server is waited for (spec 5.4), as for a brief's Generate.
 *
 * Answered, the plan is shown as Generate shows it (`showGenerated`), so the
 * week, the Calendar, the sessions' pages, the History and every conversation
 * read are asked for again. Refused, the plan and the conversation are asked
 * for again, since the refusal may say the week or the draft has moved on.
 * The error is thrown for `explain`.
 */
export function applySessionsDraft(
  client: QueryClient,
  conversationId: string,
  draftId: string,
): Promise<Plan> {
  return sendDraftUse(
    client,
    conversationId,
    `${conversationPath(conversationId)}/sessions-drafts/${encodeURIComponent(draftId)}/use`,
  )
}

/**
 * Apply the coach's draft of changes `draftId` in a conversation (step 9 of
 * stage 4). No body: the server reads the editor's commands from the stored
 * draft, applies them as one change of the week, which Undo and the History
 * know, and answers the plan as it then stands, as a draft of sessions does.
 *
 * The same draft used twice stores one change and answers the same, so it is
 * safe to send again and a sleeping server is waited for (spec 5.4). What is
 * asked for again, answered or refused, is what a draft of sessions asks for
 * again (`applySessionsDraft`). The error is thrown for `explain`.
 */
export function applyChangesDraft(
  client: QueryClient,
  conversationId: string,
  draftId: string,
): Promise<Plan> {
  return sendDraftUse(
    client,
    conversationId,
    `${conversationPath(conversationId)}/changes-drafts/${encodeURIComponent(draftId)}/use`,
  )
}

/** Send the use of a draft at `path`, and ask again for what it changes. */
async function sendDraftUse(
  client: QueryClient,
  conversationId: string,
  path: string,
): Promise<Plan> {
  try {
    const now = await whenAwake(() => postJson<Plan>(path))
    showGenerated(client, now)
    return now
  } catch (error) {
    // Not after no answer at all, as for a brief's Generate.
    if (error instanceof ApiError) {
      askPlanAgain(client)
      void client.invalidateQueries({
        queryKey: conversationKey(conversationId),
        exact: true,
      })
    }
    throw error
  }
}

/** The `client_id` of a new turn. Tests replace `make`. */
export const clientIds = {
  make: (): string => crypto.randomUUID(),
}

/** A piece of a turn as it arrives: some text of the reply, or what the coach reads. */
export type TurnPiece =
  | { event: 'text'; data: CoachTextEvent }
  | { event: 'tool'; data: CoachToolEvent }

/**
 * How a turn ended, exactly one of:
 *
 * - `done`, `stopped`, `error`: the stream's last event, with its data;
 * - `cut`: the stream ended, or the connection failed, after it had begun and
 *   before its last event. The same `client_id` sent again ("Try again")
 *   continues the turn from what the server stored, or replays it;
 * - `aborted`: the caller aborted it (Stop).
 */
export type TurnEnding =
  | { how: 'done'; data: CoachDoneEvent }
  | { how: 'stopped'; data: CoachStoppedEvent }
  | { how: 'error'; data: CoachErrorEvent }
  | { how: 'cut' }
  | { how: 'aborted' }

// What `call` below answers when the caller aborted before the stream began.
const ABORTED = Symbol('aborted')

/**
 * One turn of the coach: send what the athlete said, and follow the answer.
 *
 * Each `text` and `tool` event goes to `onPiece` as it arrives, in order; the
 * promise answers how the turn ended. A refusal before any stream (409, 404,
 * 422) is thrown as an `ApiError`, and no answer at all as a `NetworkError`,
 * as for any other request, so `explain` puts them into words.
 *
 * The request is safe to send twice: the server replays or continues the turn
 * of a `client_id` it has. So a sleeping server is waited for and asked again,
 * like a read (spec 5.4). An answer that is not a stream is taken for the
 * host's own page, which counts as no answer. Once the stream has begun,
 * nothing is sent again by itself: a cut is reported, and the athlete chooses
 * to try again.
 *
 * Aborting `signal` is Stop: it closes the connection, which the server sees
 * and ends the turn on. There is no route for it.
 */
export async function sendTurn(
  conversationId: string,
  said: CoachSaid,
  onPiece: (piece: TurnPiece) => void,
  signal: AbortSignal,
): Promise<TurnEnding> {
  const call = async (): Promise<Response | typeof ABORTED> => {
    let response: Response
    try {
      response = await request(
        'POST',
        `${conversationPath(conversationId)}/messages`,
        said,
        signal,
      )
    } catch (error) {
      if (signal.aborted) return ABORTED
      throw error
    }
    const type = response.headers.get('Content-Type') ?? ''
    if (!type.startsWith('text/event-stream') || response.body === null) {
      throw new NetworkError()
    }
    return response
  }

  let response: Response | typeof ABORTED
  try {
    response = await whenAwake(call, signal)
  } catch (error) {
    // Aborted while waiting for a sleeping server.
    if (signal.aborted) return { how: 'aborted' }
    throw error
  }
  if (response === ABORTED) return { how: 'aborted' }
  return follow(response.body as ReadableStream<Uint8Array>, onPiece, signal)
}

/** Read the stream to its last event, giving each piece as it comes. */
async function follow(
  body: ReadableStream<Uint8Array>,
  onPiece: (piece: TurnPiece) => void,
  signal: AbortSignal,
): Promise<TurnEnding> {
  const reader = body.getReader()
  const parser = new EventStreamParser()
  try {
    for (;;) {
      if (signal.aborted) return { how: 'aborted' }
      let chunk: ReadableStreamReadResult<Uint8Array>
      try {
        chunk = await reader.read()
      } catch {
        return signal.aborted ? { how: 'aborted' } : { how: 'cut' }
      }
      const events = chunk.done ? parser.end() : parser.push(chunk.value)
      for (const event of events) {
        // Nothing more is given once the caller stopped the turn.
        if (signal.aborted) return { how: 'aborted' }
        switch (event.event) {
          case 'text':
          case 'tool':
            onPiece(event)
            break
          case 'done':
            return { how: 'done', data: event.data }
          case 'stopped':
            return { how: 'stopped', data: event.data }
          case 'error':
            return { how: 'error', data: event.data }
        }
      }
      if (chunk.done) {
        return signal.aborted ? { how: 'aborted' } : { how: 'cut' }
      }
    }
  } finally {
    // Nothing more is read: after the last event, or a cut, let it go.
    reader.cancel().catch(() => {})
  }
}
