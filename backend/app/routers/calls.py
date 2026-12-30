import asyncio
from contextlib import aclosing
from dataclasses import asdict

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.call_detection import CallDetectionUnavailable, watch_calls

router = APIRouter(prefix="/api/calls", tags=["calls"])

# Tells the app not to reconnect. Also used in electron/src/call-prompt.js.
CLOSE_UNAVAILABLE = 4501


@router.websocket("/events")
async def call_events(websocket: WebSocket) -> None:
    """Sends {"type": "started" | "ended", "app": name} as calls come and go.
    Calls are only watched while a client is connected."""
    await websocket.accept()

    async def send_events() -> None:
        async with aclosing(watch_calls()) as events:
            async for event in events:
                await websocket.send_json(asdict(event))

    async def wait_for_disconnect() -> None:
        while True:
            await websocket.receive_text()

    tasks = [
        asyncio.create_task(send_events()),
        asyncio.create_task(wait_for_disconnect()),
    ]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except WebSocketDisconnect:
        pass
    except CallDetectionUnavailable as exc:
        await websocket.close(code=CLOSE_UNAVAILABLE, reason=str(exc))
    finally:
        for task in tasks:
            task.cancel()
        # Not gather(): it would replace a cancellation of this handler with its own.
        await asyncio.wait(tasks)
