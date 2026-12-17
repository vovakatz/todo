import asyncio

import pytest

from app.events import SSE_HEADERS, Broadcaster, event_stream


async def never():
    return False


async def always():
    return True


@pytest.mark.anyio
async def test_stream_delivers_published_events():
    b = Broadcaster()
    b.attach_loop(asyncio.get_running_loop())
    q = b.subscribe()
    gen = event_stream(q, never, heartbeat_seconds=5)
    assert await anext(gen) == ": connected\n\n"
    b.publish()
    assert await anext(gen) == "event: board-changed\ndata: {}\n\n"


@pytest.mark.anyio
async def test_stream_sends_heartbeat():
    b = Broadcaster()
    b.attach_loop(asyncio.get_running_loop())
    gen = event_stream(b.subscribe(), never, heartbeat_seconds=0.01)
    await anext(gen)
    assert await anext(gen) == ": ping\n\n"


@pytest.mark.anyio
async def test_publish_from_worker_thread():
    b = Broadcaster()
    b.attach_loop(asyncio.get_running_loop())
    q = b.subscribe()
    await asyncio.to_thread(b.publish)
    assert await asyncio.wait_for(q.get(), 1) == "board-changed"


@pytest.mark.anyio
async def test_stream_stops_when_client_disconnects():
    b = Broadcaster()
    b.attach_loop(asyncio.get_running_loop())
    gen = event_stream(b.subscribe(), always, heartbeat_seconds=0.01)
    await anext(gen)
    with pytest.raises(StopAsyncIteration):
        await anext(gen)


def test_events_require_sign_in(client):
    assert client.get("/api/events").status_code == 401


def test_sse_headers():
    assert SSE_HEADERS == {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
