# ws.py module (notifications handler)
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from collections import defaultdict
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import decode_token
from app.services.user_service import UserService

router = APIRouter()
_connections = defaultdict(set)  # user_id -> set[WebSocket]

@router.websocket("/notifications")
async def notifications(ws: WebSocket, db: AsyncSession = Depends(get_db)):
    auth_header = ws.headers.get("authorization")
    token = None
    if auth_header and auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
    else:
        token = ws.query_params.get("token")

    if not token:
        await ws.close(code=1008)
        return

    payload = decode_token(token)
    if not payload or "sub" not in payload:
        await ws.close(code=1008)
        return

    user_id = int(payload["sub"])
    try:
        svc = UserService(db)
        user = await svc.get_by_id(user_id)
        if not user or not user.is_active:
            await ws.close(code=1008)
            return
    except Exception:
        await ws.close(code=1011)
        return

    await ws.accept()
    _connections[user_id].add(ws)
    try:
        await ws.send_json({"type": "connected", "user_id": user_id})
        while True:
            _ = await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        _connections[user_id].discard(ws)

# Helper (example): broadcast an event to a user
async def notify_user(user_id: int, payload: dict):
    for ws in list(_connections[user_id]):
        try:
            await ws.send_json(payload)
        except Exception:
            _connections[user_id].discard(ws)