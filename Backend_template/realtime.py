# -*- coding: utf-8 -*-
"""WebSocket 实时推送中心：维护 user_id -> 连接集合，供各路由同步推送消息。

serve.py 用两个 uvicorn.Server（HTTP+HTTPS）跑同一 app，连接分布在不同线程的事件循环；
因此记录每条连接所属的 loop，推送时用 asyncio.run_coroutine_threadsafe 回到对应 loop 发送。
端口不可用时自动降级（前端保留轮询兜底），推送失败的连接自动剔除。
"""
import asyncio
import json
import threading

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from db import SessionLocal
from security import SECRET_KEY
from models import User
import jwt

router = APIRouter(tags=["实时推送"])

_conns: dict[int, set] = {}          # user_id -> set[WebSocket]
_loops: dict[WebSocket, object] = {}  # 连接 -> 所属事件循环
_lock = threading.Lock()


def _put(uid: int, ws: WebSocket, loop) -> None:
    with _lock:
        _conns.setdefault(uid, set()).add(ws)
        _loops[ws] = loop


def _drop(uid: int, ws: WebSocket) -> None:
    with _lock:
        _conns.get(uid, set()).discard(ws)
        _loops.pop(ws, None)


async def _send(ws: WebSocket, payload: dict) -> bool:
    try:
        await ws.send_json(payload)
        return True
    except Exception:
        return False


def push(uid: int, event: str, data: dict | None = None) -> int:
    """同步推送入口（可在普通 def 路由里直接调用），返回成功推送的连接数。

    event: chat / agent / order / notice / unread，前端据此刷新角标或弹通知。
    """
    payload = {"event": event, "data": data or {}, "ts": __import__("time").time()}
    with _lock:
        targets = list(_conns.get(uid, set()))
        loop_map = {ws: _loops.get(ws) for ws in targets}
    ok = 0
    for ws in targets:
        loop = loop_map.get(ws)
        if loop is None:
            continue
        try:
            future = asyncio.run_coroutine_threadsafe(_send(ws, payload), loop)
            if future.result(timeout=2):
                ok += 1
            else:
                _drop(uid, ws)
        except Exception:
            _drop(uid, ws)
    return ok


@router.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    """APP 长连接：/ws?token=<jwt>，鉴权复用登录令牌。"""
    token = ws.query_params.get("token", "")
    uid = 0
    try:
        decoded = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        uid = int(decoded.get("sub", 0))
    except Exception:
        pass
    if not uid:
        await ws.close(code=4401)
        return
    with SessionLocal() as db:
        u = db.get(User, uid)
        if not u or getattr(u, "active", 1) == 0:
            await ws.close(code=4403)
            return
    await ws.accept()
    loop = asyncio.get_running_loop()
    _put(uid, ws, loop)
    try:
        # 只接收客户端心跳/ping；服务端主动推送不依赖客户端消息
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        _drop(uid, ws)


@router.get("/ws/online")
def ws_online(uid: int = 0):
    """演示/排障：查看当前在线连接数（指定用户或全部）。"""
    with _lock:
        if uid:
            return {"online": len(_conns.get(uid, set()))}
        return {"online": sum(len(v) for v in _conns.values()), "users": len(_conns)}
