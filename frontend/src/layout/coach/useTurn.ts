import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import {
  askAgainAfterTurn,
  coachKey,
  conversationKey,
  conversationsKey,
  sendTurn,
  startConversation,
  type ConversationDetail,
  type TurnEnding,
} from '../../api/coach'
import { explainTurnEnding } from '../../api/explain'
import type { CoachSaid, ShownMessage } from '../../api/types'

/**
 * What the status line says, as the code of its words (`turnStatusWords`):
 * thinking before the first event of a turn and after each read, stopping
 * after Stop until the server's answer is read.
 */
export type TurnStatus = 'thinking' | 'stopping'

/**
 * After Stop, how long to wait before each read of the conversation. The
 * server stores the stop when it notices the closed connection, which can
 * take some seconds while the model is silent: about fifteen in all, then
 * the turn is shown as the server has it.
 */
export const READS_AFTER_STOP_MS = [1_000, 2_000, 3_000, 4_000, 5_000]

/** The turn running now, as the screen shows it while it runs. */
export interface LiveTurn {
  /** Null until the conversation it starts exists. */
  conversationId: string | null
  said: CoachSaid
  /**
   * The replies as they arrived, in order, as the stored turn will show them.
   * Only a view: the stored messages are the truth.
   */
  replies: LiveReply[]
  /** What the status line says, if anything. */
  status: TurnStatus | null
  stopping: boolean
}

/** A reply of the coach while it arrives: its text, then the labels of what it read. */
export interface LiveReply {
  text: string
  tools: string[]
}

/**
 * How a stored turn ended, where the stored conversation does not say it:
 * `explainTurnEnding` puts it into words. A turn the server holds nothing of
 * has it said under the message box instead (`onNotStored`).
 */
export interface Notice {
  conversationId: string
  clientId: string
  ending: TurnEnding
}

interface Handlers {
  /** The conversation a first message started. */
  onStarted: (id: string) => void
  /** Refused before any stream: nothing of it was stored. */
  onRefused: (said: CoachSaid, error: unknown) => void
  /** Ended, and the server holds no message of it; with how, null when nothing was sent. */
  onNotStored: (said: CoachSaid, ending: TurnEnding | null) => void
}

/**
 * One turn of the coach at a time, from the message sent to the conversation
 * as stored.
 *
 * It lives as long as the panel, which stays on the page from its first
 * opening on, so a turn goes on while the panel is closed or the screen
 * changes. Leaving the application (logging out) aborts it, as closing the
 * tab does.
 */
export function useTurn({ onStarted, onRefused, onNotStored }: Handlers) {
  const client = useQueryClient()
  const [live, setLive] = useState<LiveTurn | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  // The finished reply, for the live region: given once, when it is complete.
  const [heard, setHeard] = useState('')
  const stopper = useRef<AbortController | null>(null)
  const gone = useRef(false)

  useEffect(() => {
    gone.current = false
    return () => {
      gone.current = true
      stopper.current?.abort()
    }
  }, [])

  const update = (change: (turn: LiveTurn) => LiveTurn) =>
    setLive((turn) => (turn === null ? null : change(turn)))

  async function send(conversationId: string | null, said: CoachSaid) {
    if (stopper.current !== null) return
    const stop = new AbortController()
    stopper.current = stop
    setNotice(null)
    setHeard('')
    setLive({
      conversationId,
      said,
      replies: [],
      status: 'thinking',
      stopping: false,
    })
    try {
      let id = conversationId
      if (id === null) {
        const started = await startConversation(client)
        id = started.id
        const startedId = id
        update((turn) => ({ ...turn, conversationId: startedId }))
        onStarted(startedId)
      }
      if (stop.signal.aborted) {
        // Stopped before anything was sent: nothing is stored.
        setLive(null)
        onNotStored(said, null)
        return
      }
      const ending = await sendTurn(
        id,
        said,
        (piece) =>
          update((turn) =>
            piece.event === 'text'
              ? {
                  ...turn,
                  replies: withText(turn.replies, piece.data.text),
                  status: null,
                }
              : {
                  ...turn,
                  replies: withRead(turn.replies, piece.data.label),
                  // The label is in its reply's list; the coach works on what it read.
                  status: 'thinking',
                },
          ),
        stop.signal,
      )
      if (ending.how === 'aborted') {
        // The reads below asked for the conversation; the rest is asked here.
        await readUntilEnded(id, said.client_id)
        void client.invalidateQueries({ queryKey: coachKey, exact: true })
        void client.invalidateQueries({ queryKey: conversationsKey })
      } else {
        update((turn) => ({ ...turn, status: null }))
        await askAgainAfterTurn(client, id)
      }
      if (gone.current) return
      const stored = client.getQueryData<ConversationDetail>(
        conversationKey(id),
      )
      const sentence = explainTurnEnding(ending)
      const turn = turnOf(stored?.messages ?? [], said.client_id)
      setNotice(
        sentence === null || turn === null
          ? null
          : { conversationId: id, clientId: said.client_id, ending },
      )
      setHeard(
        [
          ...(turn?.replies.map((reply) => reply.text) ?? []),
          turn?.athlete.ended?.sentence ?? sentence ?? '',
        ]
          .filter((part) => part !== '')
          .join('\n\n'),
      )
      setLive(null)
      if (turn === null) onNotStored(said, ending)
    } catch (error) {
      if (gone.current) return
      setLive(null)
      onRefused(said, error)
    } finally {
      stopper.current = null
    }
  }

  /** Read the conversation again, a few times, until the server has stored the stop. */
  async function readUntilEnded(id: string, clientId: string) {
    update((turn) => ({ ...turn, status: 'stopping' }))
    for (const wait of READS_AFTER_STOP_MS) {
      await new Promise((resolve) => setTimeout(resolve, wait))
      if (gone.current) return
      await client.invalidateQueries({
        queryKey: conversationKey(id),
        exact: true,
      })
      const stored = client.getQueryData<ConversationDetail>(
        conversationKey(id),
      )
      const turn = turnOf(stored?.messages ?? [], clientId)
      if (turn?.athlete.ended) return
    }
  }

  function stop() {
    if (stopper.current === null || stopper.current.signal.aborted) return
    update((turn) => ({ ...turn, stopping: true, status: 'stopping' }))
    stopper.current.abort()
  }

  return { live, notice, heard, send, stop }
}

/**
 * The replies with a piece of text added: to the reply under way, or as the
 * start of the next one when the reply under way has read something since.
 */
function withText(replies: LiveReply[], text: string): LiveReply[] {
  const last = replies.at(-1)
  if (last === undefined || last.tools.length > 0)
    return [...replies, { text, tools: [] }]
  return [...replies.slice(0, -1), { ...last, text: last.text + text }]
}

/** The replies with the label of a read added to the reply under way. */
function withRead(replies: LiveReply[], label: string): LiveReply[] {
  const last = replies.at(-1)
  if (last === undefined) return [{ text: '', tools: [label] }]
  return [...replies.slice(0, -1), { ...last, tools: [...last.tools, label] }]
}

/** A turn as stored: the athlete's message and the coach's replies after it. */
export interface StoredTurn {
  athlete: ShownMessage
  replies: ShownMessage[]
}

/** The stored turn of a `client_id`, if the server holds it. */
export function turnOf(
  messages: ShownMessage[],
  clientId: string,
): StoredTurn | null {
  return (
    turnsOf(messages).find((turn) => turn.athlete.client_id === clientId) ??
    null
  )
}

/** The messages as turns, in order. A reply before any message of the athlete is left out. */
export function turnsOf(messages: ShownMessage[]): StoredTurn[] {
  const turns: StoredTurn[] = []
  for (const message of messages) {
    if (message.role === 'athlete')
      turns.push({ athlete: message, replies: [] })
    else turns.at(-1)?.replies.push(message)
  }
  return turns
}
