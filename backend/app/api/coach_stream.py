"""A turn of the coach, run beside the response that streams it (spec 15; step C1 of the coach).

The loop (`app.chat.loop.run_turn`) is synchronous and blocks while the model
thinks, and the response has to go on sending keep-alives meanwhile, and stop
the model's work when the client goes away. So:

- One conversation has one turn at a time in this process (`CoachTurns`). The
  route takes the conversation without waiting, and refuses when it cannot.
  Production is one process: the image starts one uvicorn, without workers.
- The turn runs in one worker thread of its own (`TurnStream`), which reads the
  loop's events and puts each, already written as a server-sent event, on a
  bounded queue. Whatever happens, the thread frees the conversation and then
  puts the end marker, in that order, so a client that read the whole stream
  finds the conversation free.
- The response reads the queue, and writes a keep-alive comment when nothing
  came for `keep_alive_seconds`. It never waits for the thread.
- When the client goes away, the response is cancelled (Starlette listens for
  the disconnect beside the body, for the ASGI version uvicorn speaks) and the
  stop is set (`TurnResponse`). The loop asks for it at every event of the
  provider and between two tool calls: it then stores the text so far as a
  stopped message and ends, and the thread ends with it. Its events are dropped
  from then on, since nobody reads them.
- A thread whose events are no longer read stops by itself too: it waits at
  most `STALL_SECONDS` for room on a full queue, then sets the stop.

The worst case of a closed connection is a provider that sends nothing for a
long time (the library drops the provider's own keep-alives): the loop gets no
moment to notice the stop until the provider's next event, or until the
provider's client gives up a read. The Claude client waits at most the turn's
seconds for one read, and before an answer has begun the library tries twice
more, so the conversation can stay taken for about three times the turn's
seconds and the library's short pauses between tries. A new message meanwhile
is refused with the fixed sentence of a running turn. A read given up is a
provider error, which leaves the turn unfinished, so the same `client_id`
continues it.
"""

import logging
import threading
import uuid

logger = logging.getLogger("app.chat")

# A comment line of the event stream: nothing for the client, but it keeps the
# connection from looking idle to the proxies on the way.
KEEP_ALIVE = b": keep-alive\n\n"
# How long the response stays silent before it writes a keep-alive.
KEEP_ALIVE_SECONDS = 10.0
# How many events wait for the response at most. A turn makes far fewer unless
# nobody reads them.
QUEUE_SIZE = 256
# How long the thread waits for room on a full queue before it gives up the turn.
STALL_SECONDS = 30.0
# How often a thread that waits for room looks at the stop.
_PUT_SECONDS = 0.1


class CoachTurns:
    """The conversations with a turn running in this process, and the threads that run them.

    It dies with the process, so a restart cannot leave a conversation taken.
    """

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._taken: set[uuid.UUID] = set()
        self._threads: list[threading.Thread] = []

    def take(self, conversation_id: uuid.UUID) -> bool:
        """Take the conversation for a turn, without waiting; False when a turn has it."""
        with self._guard:
            if conversation_id in self._taken:
                return False
            self._taken.add(conversation_id)
            return True

    def release(self, conversation_id: uuid.UUID) -> None:
        """Free the conversation. Freeing one that is free does nothing."""
        with self._guard:
            self._taken.discard(conversation_id)

    def taken(self, conversation_id: uuid.UUID) -> bool:
        with self._guard:
            return conversation_id in self._taken

    def started(self, thread: threading.Thread) -> None:
        """Keep the thread of a turn, forgetting those that ended."""
        with self._guard:
            self._threads = [one for one in self._threads if one.is_alive()]
            self._threads.append(thread)

    def threads(self) -> tuple[threading.Thread, ...]:
        """The threads of turns that may still be running."""
        with self._guard:
            return tuple(self._threads)
