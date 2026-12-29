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
  finds the conversation free. The thread speaks English; the `encode` it is given
  writes an event in the language of the request.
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

import asyncio
import logging
import queue
import threading
import time
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass

from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from app.chat.loop import Done, Failed, Stopped, TurnEvent
from app.words.languages import DEFAULT
from app.words.wording import speaking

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


@dataclass(frozen=True)
class Interrupted:
    """The turn ended in an exception of ours, or without its last event."""


type Outcome = TurnEvent | Interrupted

# Run the turn: given what to ask for a stop, the loop's events.
type RunTurn = Callable[[Callable[[], bool]], Iterator[TurnEvent]]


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


class _End:
    """The last item of the queue: nothing follows."""


_END = _End()


def _last(event: TurnEvent) -> bool:
    return isinstance(event, Done | Stopped | Failed)


class TurnStream:
    """One turn: its worker thread, its queue, its stop, and the body of its response.

    Made inside the event loop that serves the response, after the route took
    the conversation; from `start` on, the thread frees it.
    """

    def __init__(
        self,
        *,
        turns: CoachTurns,
        conversation_id: uuid.UUID,
        run: RunTurn,
        encode: Callable[[Outcome], bytes],
        keep_alive_seconds: float,
    ) -> None:
        self.turns = turns
        self.conversation_id = conversation_id
        self.run = run
        self.encode = encode
        self.keep_alive_seconds = keep_alive_seconds
        self.stop = threading.Event()
        self._loop = asyncio.get_running_loop()
        self._ready = asyncio.Event()
        self._queue: queue.Queue[bytes | _End] = queue.Queue(QUEUE_SIZE)

    def start(self) -> None:
        """Start the worker thread. If it cannot start, the conversation is freed here."""
        thread = threading.Thread(target=self._work, name="coach-turn", daemon=True)
        try:
            self.turns.started(thread)
            thread.start()
        except BaseException:
            self.turns.release(self.conversation_id)
            raise

    # --- the worker thread ---

    def _work(self) -> None:
        # The coach reads English and its turn is stored in English, whatever language the
        # request asks for: said here, and not left to whether a thread takes the context
        # of the one that starts it. `encode` alone speaks the request's, an event at a time.
        with speaking(DEFAULT):
            self._run_to_its_end()

    def _run_to_its_end(self) -> None:
        ended = False
        try:
            for event in self.run(self.stop.is_set):
                if ended:
                    # Nothing goes out after the last event.
                    continue
                self._put(self.encode(event))
                ended = _last(event)
            if not ended:
                logger.warning("The coach's turn ended without its last event")
        except Exception as error:
            # By its type only: its message could hold the athlete's data.
            logger.warning("The coach's turn ended in an error: %s", type(error).__name__)
        finally:
            try:
                if not ended:
                    self._put(self.encode(Interrupted()))
            finally:
                self.turns.release(self.conversation_id)
                self._put(_END)

    def _put(self, item: bytes | _End) -> None:
        """Put an item on the queue for the response, unless the stop is set: then nobody
        reads it. A queue that stays full for `STALL_SECONDS` sets the stop."""
        deadline = time.monotonic() + STALL_SECONDS
        while not self.stop.is_set():
            try:
                self._queue.put(item, timeout=_PUT_SECONDS)
            except queue.Full:
                if time.monotonic() >= deadline:
                    logger.warning("The coach's stream was not read: its turn is stopped")
                    self.stop.set()
                continue
            self._wake()
            return

    def _wake(self) -> None:
        try:
            self._loop.call_soon_threadsafe(self._ready.set)
        except RuntimeError:
            # The event loop is closed: the response is gone.
            self.stop.set()

    # --- the response ---

    async def body(self) -> AsyncIterator[bytes]:
        """The events as they come, and a keep-alive after each silence of
        `keep_alive_seconds`, until the end marker."""
        while True:
            # Cleared before the queue is looked at, so a wake that comes after
            # the look is not lost.
            self._ready.clear()
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                try:
                    await asyncio.wait_for(self._ready.wait(), self.keep_alive_seconds)
                except TimeoutError:
                    yield KEEP_ALIVE
                continue
            if isinstance(item, _End):
                return
            yield item


class TurnResponse(StreamingResponse):
    """The stream of a turn. However the response ends, read to its end, cancelled by a
    client that went away, or failed, the turn's stop is set."""

    def __init__(self, stream: TurnStream) -> None:
        super().__init__(
            stream.body(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )
        self._stream = stream

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._stream.stop.set()
