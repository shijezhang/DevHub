from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.time import iso_z, utcnow

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    container = websocket.app.state.container
    hub = container.hub
    await hub.connect(websocket)
    try:
        await websocket.send_json(
            {
                "type": "hello",
                "timestamp": iso_z(utcnow()),
                "data": {
                    "version": container.settings.version,
                    "connections": hub.connection_count,
                },
            }
        )
        while True:
            message = await websocket.receive_text()
            if message.strip().lower() == "ping":
                await websocket.send_json(
                    {"type": "pong", "timestamp": iso_z(utcnow()), "data": {}}
                )
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await hub.disconnect(websocket)
