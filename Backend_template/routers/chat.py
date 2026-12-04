"""用户聊天：双向文本/图片/视频/文件消息 + AI 助手问答。

AI 助手用 receiver_id=0 表示，发消息给它时后端自动调用通义千问并回写一条 ai 消息。
上传文件存到 static/uploads/，经 /static/uploads/ 对外访问。
"""
import io
import os
import uuid
from pathlib import Path

import qrcode
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from config import BASE_DIR
from db import bj_now, get_db
from models import Message, User
from routers.ai import ask_qwen
from security import current_user

router = APIRouter(prefix="/mobile/chat", tags=["APP 消息"])

UPLOAD_DIR = BASE_DIR / "static" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD = 30 * 1024 * 1024  # 30MB

# 扩展名白名单：按类别限制，避免上传可执行文件
ALLOWED = {
    "image": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".heif"},
    "video": {".mp4", ".mov", ".m4v", ".webm"},
    "file": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
             ".txt", ".zip", ".rar", ".7z", ".csv"},
}


def _name(uid: int, peer: int) -> str:
    if peer == 0:
        return "AI 智能助手"
    return f"用户{uid} 与 {peer}"


def _peer_info(db: Session, peer: int):
    if peer == 0:
        return {"id": 0, "display_name": "AI 智能助手", "avatar": "", "is_ai": True}
    u = db.get(User, peer)
    return {"id": peer,
            "display_name": (u.display_name or u.username) if u else f"用户{peer}",
            "avatar": u.avatar if u else "", "is_ai": False}


@router.get("/contacts")
def contacts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """可选联系人：全部其他用户 + AI 助手（置顶）。"""
    ai = {"id": 0, "display_name": "AI 智能助手", "avatar": "", "is_ai": True, "phone": ""}
    others = db.scalars(select(User).where(User.id != user.id).limit(100)).all()
    return [ai] + [{
        "id": u.id, "display_name": u.display_name or u.username,
        "avatar": u.avatar or "", "is_ai": False,
        "phone": u.bound_phone or "",
    } for u in others]


@router.get("/qrcode")
def my_qrcode(request: Request, user: User = Depends(current_user)):
    """我的专属二维码：内容为直达与我聊天的链接，手机相机扫码即可打开。"""
    base = str(request.base_url).rstrip("/")
    url = f"{base}/app/#/chat/{user.id}"
    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png",
                    headers={"Cache-Control": "no-store"})


@router.get("/conversations")
def conversations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """会话列表：每个对端的最新一条消息 + 未读数，按最新时间倒序。"""
    rows = db.execute(
        select(Message).where(or_(Message.sender_id == user.id, Message.receiver_id == user.id))
        .order_by(Message.id.desc()).limit(1000)
    ).scalars().all()
    seen = {}
    for m in rows:
        peer = m.receiver_id if m.sender_id == user.id else m.sender_id
        if peer not in seen:
            seen[peer] = m
    out = []
    for peer, last in seen.items():
        unread = db.scalar(select(func.count()).select_from(Message).where(
            Message.sender_id == peer, Message.receiver_id == user.id, Message.is_read == 0)) or 0
        info = _peer_info(db, peer)
        info.update({
            "last": "[消息已撤回]" if last.msg_type == "recall" else
                    "[消息已删除]" if str(user.id) in (last.deleted_by or "").split(",") else
                    (last.content or ("[图片]" if last.msg_type == "image" else
                                      "[视频]" if last.msg_type == "video" else
                                      "[文件]" if last.msg_type == "file" else "")),
            "last_type": last.msg_type,
            "time": last.created_at.strftime("%m-%d %H:%M") if last.created_at else "",
            "unread": unread,
        })
        out.append(info)
    out.sort(key=lambda x: x["time"], reverse=True)
    return out


@router.get("/messages/{peer_id}")
def messages(peer_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """拉取与某人的聊天记录（peer_id=0 为 AI 会话），并把对方消息标记已读。
    自己删除过的消息（deleted_by 含本人 id）不下发。"""
    rows = db.scalars(select(Message).where(
        or_(
            (Message.sender_id == user.id) & (Message.receiver_id == peer_id),
            (Message.sender_id == peer_id) & (Message.receiver_id == user.id),
        )
    ).order_by(Message.id.asc()).limit(300)).all()
    for m in rows:
        if m.receiver_id == user.id and not m.is_read:
            m.is_read = 1
    db.commit()
    out = []
    for m in rows:
        if str(user.id) in (m.deleted_by or "").split(","):
            continue  # 我删掉的消息，自己不再可见
        expired = bool(m.created_at and (bj_now() - m.created_at).total_seconds() > 120)
        out.append({
            "id": m.id, "from_me": m.sender_id == user.id, "msg_type": m.msg_type,
            "content": m.content, "file_url": m.file_url, "file_name": m.file_name,
            "time": m.created_at.strftime("%H:%M") if m.created_at else "",
            "read": bool(m.is_read),  # 我发的消息：对方是否已读
            "expired": expired,       # 超 2 分钟：只能删除（仅自己不可见），不能撤回
        })
    return out


@router.get("/user-card/{peer_id}")
def user_card(peer_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """对方资料卡：带隐私脱敏——只返回昵称/头像/注册月份/脱敏手机号/绑定状态，
    登录账号、完整手机号、微信 QQ 昵称均为隐私，不下发。"""
    u = db.get(User, peer_id)
    if not u:
        raise HTTPException(404, "用户不存在")
    phone = u.bound_phone or ""
    masked = phone[:3] + "****" + phone[7:] if len(phone) == 11 else ""
    return {
        "id": u.id,
        "display_name": u.display_name or u.username,
        "avatar": u.avatar or "",
        "member_since": u.created_at.strftime("%Y-%m") if u.created_at else "",
        "phone_masked": masked,
        "has_wechat": bool(u.bound_wechat),
        "has_qq": bool(u.bound_qq),
    }


class SendIn(BaseModel):
    receiver_id: int
    content: str = ""
    msg_type: str = "text"
    file_url: str = ""
    file_name: str = ""


@router.post("/send")
def send(body: SendIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """发送一条消息；若发给 AI 助手则自动调用通义千问生成回复。"""
    if body.receiver_id == user.id:
        raise HTTPException(400, "不能给自己发消息")
    if body.msg_type not in ("text", "image", "video", "file"):
        raise HTTPException(400, "消息类型不支持")
    if body.msg_type == "text" and not body.content.strip():
        raise HTTPException(400, "消息内容不能为空")
    if body.receiver_id != 0 and not db.get(User, body.receiver_id):
        raise HTTPException(404, "联系人不存在")

    msg = Message(sender_id=user.id, receiver_id=body.receiver_id, content=body.content[:2000],
                  msg_type=body.msg_type, file_url=body.file_url, file_name=body.file_name,
                  is_read=0)
    db.add(msg)
    db.commit()
    db.refresh(msg)

    if body.receiver_id == 0:
        history = db.scalars(select(Message).where(
            or_(
                (Message.sender_id == user.id) & (Message.receiver_id == 0),
                (Message.sender_id == 0) & (Message.receiver_id == user.id),
            )
        ).order_by(Message.id.desc()).limit(12)).all()[::-1]
        h = [{"role": "user" if m.sender_id == user.id else "assistant", "content": m.content}
             for m in history if m.msg_type in ("text", "ai")]
        answer = ask_qwen(body.content or "请看一下这个文件", h, db)
        reply = Message(sender_id=0, receiver_id=user.id, content=answer, msg_type="ai", is_read=0)
        db.add(reply)
        db.commit()
        db.refresh(reply)
        return {"ok": True, "message_id": msg.id, "reply_id": reply.id}

    return {"ok": True, "message_id": msg.id}


@router.post("/recall/{message_id}")
def recall(message_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """撤回自己发的消息（2 分钟内），撤回后双方都看到「撤回了一条消息」。"""
    m = db.get(Message, message_id)
    if not m:
        raise HTTPException(404, "消息不存在")
    if m.sender_id != user.id:
        raise HTTPException(403, "只能撤回自己发的消息")
    if m.msg_type == "recall":
        return {"ok": True}
    if m.created_at and (bj_now() - m.created_at).total_seconds() > 120:
        raise HTTPException(400, "发送超过 2 分钟的消息不能撤回了")
    m.msg_type = "recall"
    m.content = ""
    m.file_url = ""
    m.file_name = ""
    db.commit()
    return {"ok": True}


@router.post("/delete/{message_id}")
def delete_message(message_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """删除消息：仅自己看不到（对方和服务器记录保留），会话双方均可操作自己的视图。"""
    m = db.get(Message, message_id)
    if not m:
        raise HTTPException(404, "消息不存在")
    if user.id not in (m.sender_id, m.receiver_id):
        raise HTTPException(403, "只能删除自己会话中的消息")
    ids = (m.deleted_by or "").split(",")
    if str(user.id) not in ids:
        ids.append(str(user.id))
        m.deleted_by = ",".join(x for x in ids if x)
        db.commit()
    return {"ok": True}


@router.post("/upload")
async def upload(file: UploadFile = File(...), kind: str = Form("file"),
                 user: User = Depends(current_user)):
    """上传图片/视频/文件，返回可通过 /static/uploads/ 访问的 URL。

    kind 必须用 Form 接收——前端把 kind 放在 multipart 表单体里，
    如果声明成普通参数 FastAPI 会去 URL 查询串找，永远拿到默认值 file。
    类型按扩展名自动纠正，避免按钮选错导致误判。"""
    ext = Path(file.filename or "").suffix.lower()
    kind = next((k for k, exts in ALLOWED.items() if ext in exts), kind)
    allow = ALLOWED.get(kind, ALLOWED["file"])
    if ext not in allow:
        raise HTTPException(400, f"{kind} 类型不支持：{ext or '无扩展名'}")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(400, "文件不能超过 30MB")
    sub = UPLOAD_DIR / str(user.id)
    sub.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    (sub / name).write_bytes(data)
    return {"ok": True, "url": f"/static/uploads/{user.id}/{name}",
            "file_name": (file.filename or name)[:200], "size": len(data)}
