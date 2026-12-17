"""Live updates: an in-memory broadcaster and a Server-Sent Events stream.

The broadcaster lives in this process's memory, so the server must run with a
single worker (see Dockerfile and docker-compose.yml).
"""
import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from app.auth import member_from_session

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}

router = APIRouter()


class Broadcaster:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._subscribers: set[asyncio.Queue[str]] = set()

    def attach_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self) -> asyncio.Queue[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[str]) -> None:
        self._subscribers.discard(queue)

    def publish(self, event: str = "board-changed") -> None:
        """Safe to call from any thread (sync routes run in a thread pool)."""
        if self._loop is None or self._loop.is_closed():
            return
        try:
            self._loop.call_soon_threadsafe(self._deliver, event)
        except RuntimeError:  # loop shut down between the check and the call
            pass

    def _deliver(self, event: str) -> None:
        for queue in list(self._subscribers):
            if not queue.full():  # a stuck client refetches everything on reconnect anyway
                queue.put_nowait(event)


async def event_stream(
    queue: asyncio.Queue[str],
    is_disconnected: Callable[[], Awaitable[bool]],
    heartbeat_seconds: float,
) -> AsyncIterator[str]:
    yield ": connected\n\n"
    while True:
        if await is_disconnected():
            return
        try:
            name = await asyncio.wait_for(queue.get(), timeout=heartbeat_seconds)
        except asyncio.TimeoutError:
            # Keeps DSM's nginx proxy (60 s idle timeout) from closing the stream.
            yield ": ping\n\n"
            continue
        yield f"event: {name}\ndata: {{}}\n\n"


def notify_board_changed(request: Request) -> None:
    request.app.state.broadcaster.publish()


@router.get("/api/events")
async def events(request: Request) -> StreamingResponse:
    # Check the session with a short-lived DB session. Never hold one for the life
    # of the stream: every transaction takes SQLite's write lock (BEGIN IMMEDIATE).
    def _check_signed_in() -> None:
        with request.app.state.session_factory.begin() as db:
            member_from_session(request, db)

    await run_in_threadpool(_check_signed_in)

    broadcaster: Broadcaster = request.app.state.broadcaster
    queue = broadcaster.subscribe()
    heartbeat = request.app.state.settings.sse_heartbeat_seconds

    async def stream() -> AsyncIterator[str]:
        try:
            async for chunk in event_stream(queue, request.is_disconnected, heartbeat):
                yield chunk
        finally:
            broadcaster.unsubscribe(queue)

    return StreamingResponse(stream(), media_type="text/event-stream", headers=SSE_HEADERS)
