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
} from '../../api/coach'
import { explainTurnEnding } from '../../api/explain'
import type { CoachSaid, ShownMessage } from '../../api/types'

/** What the status line says before the first event of a turn. */
export const THINKING = 'The coach is thinking'

/** What it says after Stop, until the server's answer is read. */
export const STOPPING = 'Stopping'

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
  /** The reply's text as it arrived. Only a view: the stored messages are the truth. */
  text: string
  /** The labels of what the coach read, as they arrived. */
  tools: string[]
  /** What the status line says, if anything. */
  status: string | null
  stopping: boolean
}

/** A sentence about how a turn ended that the stored conversation does not hold. */
export interface Notice {
  conversationId: string
  clientId: string
  sentence: string
}

interface Handlers {
  /** The conversation a first message started. */
  onStarted: (id: string) => void
  /** Refused before any stream: nothing of it was stored. */
  onRefused: (said: CoachSaid, error: unknown) => void
  /** Ended, and the server holds no message of it. */
  onNotStored: (said: CoachSaid) => void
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
      text: '',
      tools: [],
      status: THINKING,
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
        onNotStored(said)
        return
      }
      const ending = await sendTurn(
        id,
        said,
        (piece) =>
          update((turn) =>
            piece.event === 'text'
              ? { ...turn, text: turn.text + piece.data.text, status: null }
              : {
                  ...turn,
                  tools: [...turn.tools, piece.data.label],
                  status: piece.data.label,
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
        sentence === null
          ? null
          : { conversationId: id, clientId: said.client_id, sentence },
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
      if (turn === null) onNotStored(said)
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
    update((turn) => ({ ...turn, status: STOPPING }))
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
    update((turn) => ({ ...turn, stopping: true, status: STOPPING }))
    stopper.current.abort()
  }

  return { live, notice, heard, send, stop }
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
