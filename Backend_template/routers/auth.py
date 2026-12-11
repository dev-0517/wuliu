import base64
import io
import os
import random
import re
import secrets
import time
import uuid
from datetime import timedelta

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from db import get_db
from models import User
from schemas import LoginIn, PhoneLoginIn, PhoneSendIn, QrCreateOut, QrPollOut, RegisterIn, TokenOut, UserOut
from security import create_token, current_user, hash_password, require_admin, verify_password
from sms import send_sms, sms_configured

router = APIRouter(prefix="/auth", tags=["认证"])

# 演示环境：短信验证码与扫码登录状态存内存（真实环境应接短信服务商/微信开放平台回调）
_sms_codes: dict[str, tuple[str, float]] = {}   # phone -> (code, expire_ts)
_qr_logins: dict[str, dict] = {}                # uuid -> {"status": waiting|confirmed, "token": ..., "user": ...}

SMS_TTL = 300          # 验证码 5 分钟有效
QR_TTL = 300           # 扫码二维码 5 分钟有效


def _cleanup():
    now = time.time()
    for k in [k for k, (_, exp) in _sms_codes.items() if exp < now]:
        _sms_codes.pop(k, None)
    for k, v in list(_qr_logins.items()):
        if v.get("expire", now + QR_TTL) < now:
            _qr_logins.pop(k, None)


def _token_out(user: User) -> TokenOut:
    return TokenOut(token=create_token(user), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == payload.username))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "用户名或密码错误")
    if getattr(user, "active", 1) == 0:
        raise HTTPException(403, "该账号已被停用，请联系管理员")
    return _token_out(user)


@router.post("/register", response_model=TokenOut)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.username == payload.username)):
        raise HTTPException(409, "该用户名已被注册")
    # 用户名是 11 位手机号时，注册即默认绑定该手机号
    bound = payload.username if re.fullmatch(r"1\d{10}", payload.username) else ""
    user = User(username=payload.username, password_hash=hash_password(payload.password), role="operator",
                bound_phone=bound)
    db.add(user)
    db.commit()
    db.refresh(user)
    return _token_out(user)


@router.post("/sms/send")
def sms_send(payload: PhoneSendIn, db: Session = Depends(get_db)):
    """发送短信验证码。已配置短信服务则真实下发，否则演示模式回显。"""
    _cleanup()
    code = f"{random.randint(0, 999999):06d}"
    _sms_codes[payload.phone] = (code, time.time() + SMS_TTL)
    if sms_configured():
        try:
            send_sms(payload.phone, code)
            return {"ok": True, "expire_in": SMS_TTL,
                    "message": "验证码已发送到你的手机，请查收短信"}
        except Exception as exc:
            # 发送失败则作废该验证码，避免演示回显泄露
            _sms_codes.pop(payload.phone, None)
            raise HTTPException(502, f"短信发送失败：{exc}")
    return {"ok": True, "expire_in": SMS_TTL, "demo_code": code,
            "message": "演示环境未配置短信服务，验证码已直接回显"}


@router.post("/phone-login", response_model=TokenOut)
def phone_login(payload: PhoneLoginIn, db: Session = Depends(get_db)):
    """手机号 + 验证码登录，首次登录自动注册。"""
    _cleanup()
    item = _sms_codes.get(payload.phone)
    if not item or item[0] != payload.code or item[1] < time.time():
        raise HTTPException(401, "验证码错误或已过期")
    _sms_codes.pop(payload.phone, None)
    user = db.scalar(select(User).where(User.username == payload.phone))
    if user and getattr(user, "active", 1) == 0:
        raise HTTPException(403, "该账号已被加入黑名单，无法登录")
    if not user:
        user = User(username=payload.phone, password_hash=hash_password(secrets.token_hex(16)), role="operator",
                    bound_phone=payload.phone)
        db.add(user)
        db.commit()
        db.refresh(user)
    elif not getattr(user, "bound_phone", ""):
        user.bound_phone = payload.phone   # 老用户手机号登录，补绑手机号
        db.commit()
        db.refresh(user)
    return _token_out(user)


@router.post("/social-login", response_model=TokenOut)
def social_login(payload: dict, db: Session = Depends(get_db)):
    """微信/QQ 一键登录（演示模式）：按 openid 查找或自动创建账号并绑定。"""
    provider = str(payload.get("provider", "")).strip()
    openid = str(payload.get("openid", "")).strip()
    nickname = str(payload.get("nickname", "")).strip()[:30]
    if provider not in ("wechat", "qq"):
        raise HTTPException(400, "仅支持 wechat / qq 授权登录")
    if not openid:
        # 演示环境未接开放平台：用昵称生成稳定的演示 openid
        if not nickname:
            raise HTTPException(400, "演示登录请提供昵称")
        openid = f"demo_{provider}_{nickname}"
    username = f"{provider}_{openid}"[:50]
    user = db.scalar(select(User).where(User.username == username))
    if not user:
        user = User(username=username, password_hash=hash_password(secrets.token_hex(16)),
                    role="operator", display_name=nickname or provider)
        if provider == "wechat":
            user.bound_wechat = nickname or openid
        else:
            user.bound_qq = nickname or openid
        db.add(user)
        db.commit()
        db.refresh(user)
    if getattr(user, "active", 1) == 0:
        raise HTTPException(403, "该账号已被停用")
    return _token_out(user)


@router.post("/qr/create", response_model=QrCreateOut)
def qr_create(request: Request, db: Session = Depends(get_db)):
    """生成扫码登录二维码：内容为手机端确认页链接，真二维码由后端绘制。"""
    _cleanup()
    qid = uuid.uuid4().hex
    _qr_logins[qid] = {"status": "waiting", "expire": time.time() + QR_TTL}
    base = (os.getenv("PUBLIC_BASE_URL") or str(request.base_url)).rstrip("/")
    confirm_url = f"{base}/app/#/scan-confirm?uuid={qid}"
    img = qrcode.make(confirm_url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    return QrCreateOut(uuid=qid, expire_in=QR_TTL, qr=data_url, confirm_url=confirm_url)


@router.get("/qr/poll", response_model=QrPollOut)
def qr_poll(uuid: str, db: Session = Depends(get_db)):
    """前端轮询扫码状态；confirmed 时返回 token 并使二维码失效（一次性）。"""
    _cleanup()
    item = _qr_logins.get(uuid)
    if not item:
        return QrPollOut(status="expired")
    if item["status"] == "confirmed":
        _qr_logins.pop(uuid, None)
        return QrPollOut(status="confirmed", token=item["token"], user=item["user"])
    return QrPollOut(status="waiting")


@router.post("/qr/confirm", response_model=TokenOut)
def qr_confirm(uuid: str, db: Session = Depends(get_db),
               user: User = Depends(current_user)):
    """手机端扫码后确认：把当前已登录用户绑定到该二维码，电脑端轮询取得同一登录态。"""
    _cleanup()
    item = _qr_logins.get(uuid)
    if not item:
        raise HTTPException(404, "二维码已过期，请刷新")
    if getattr(user, "active", 1) == 0:
        raise HTTPException(403, "该账号已被停用，无法扫码登录")
    out = _token_out(user)
    item["status"] = "confirmed"
    item["token"] = out.token
    item["user"] = out.user.model_dump()
    return out


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return UserOut.model_validate(user)


# ---------- 后台用户管理 ----------
def _user_out(u: User) -> dict:
    return {
        "id": u.id, "username": u.username, "role": u.role,
        "account_type": getattr(u, "account_type", "app") or "app",
        "active": 1 if getattr(u, "active", 1) != 0 else 0,
        "display_name": getattr(u, "display_name", "") or "",
        "bound_phone": getattr(u, "bound_phone", "") or "",
        "bound_wechat": getattr(u, "bound_wechat", "") or "",
        "bound_qq": getattr(u, "bound_qq", "") or "",
        "created_at": (u.created_at + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M") if u.created_at else "",
    }


@router.get("/admin/users")
def admin_users(account_type: str = Query("app"), _: User = Depends(current_user), db: Session = Depends(get_db)):
    """按账号类型返回：app=APP用户（默认），staff=后台账号，all=全部。"""
    q = select(User)
    if account_type in ("app", "staff"):
        q = q.where(User.account_type == account_type)
    rows = db.scalars(q.order_by(User.id)).all()
    return [_user_out(u) for u in rows]


@router.post("/admin/users")
def admin_user_create(payload: dict, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", ""))
    account_type = payload.get("account_type", "app")
    if account_type not in ("app", "staff"):
        raise HTTPException(400, "账号类型只能是 app 或 staff")
    role = payload.get("role", "operator")
    if account_type == "app":
        role = "operator"  # APP 用户统一按 operator 授权访问手机端接口
    if not username or not password:
        raise HTTPException(400, "账号和密码必填")
    if role not in ("admin", "operator"):
        raise HTTPException(400, "角色只能是 admin 或 operator")
    if role == "admin" and actor.role != "admin":
        raise HTTPException(403, "只有管理员能创建管理员账号")
    if db.scalar(select(User).where(User.username == username)):
        raise HTTPException(409, "该账号已存在")
    u = User(username=username, password_hash=hash_password(password), role=role,
             account_type=account_type,
             active=int(payload.get("active", 1)),
             display_name=str(payload.get("display_name", "") or ""),
             bound_phone=str(payload.get("bound_phone", "") or ""))
    db.add(u)
    db.commit()
    db.refresh(u)
    return _user_out(u)


@router.put("/admin/users/{uid}")
def admin_user_update(uid: int, payload: dict, admin: User = Depends(current_user), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "用户不存在")
    # 提权类操作（改账号类型 / 改角色）仅管理员可执行
    if ("account_type" in payload or "role" in payload) and admin.role != "admin":
        raise HTTPException(403, "只有管理员能修改账号类型或角色")
    if "account_type" in payload:
        at = payload["account_type"]
        if at not in ("app", "staff"):
            raise HTTPException(400, "账号类型只能是 app 或 staff")
        if u.id == admin.id and at != "staff":
            raise HTTPException(400, "不能修改当前登录账号的类型")
        if u.role == "admin" and at == "app":
            n = db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.active != 0)) or 0
            if n <= 1:
                raise HTTPException(400, "不能把最后一个启用的管理员改成APP用户")
        u.account_type = at
        if at == "app":
            u.role = "operator"
    if "role" in payload:
        role = payload["role"]
        if role not in ("admin", "operator"):
            raise HTTPException(400, "角色只能是 admin 或 operator")
        if u.id == admin.id and role != admin.role:
            raise HTTPException(400, "不能修改自己的角色")
        if u.role == "admin" and role != "admin":
            n = db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.active != 0)) or 0
            if n <= 1:
                raise HTTPException(400, "不能降级最后一个启用的管理员")
        u.role = role
    if "active" in payload:
        active = int(payload["active"])
        if u.id == admin.id and active == 0:
            raise HTTPException(400, "不能停用当前登录的账号")
        if u.role == "admin" and u.id != admin.id and admin.role != "admin":
            raise HTTPException(403, "只有管理员能停用管理员账号")
        if u.role == "admin" and active == 0:
            n = db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.active != 0)) or 0
            if n <= 1:
                raise HTTPException(400, "不能停用最后一个启用的管理员")
        u.active = 0 if active == 0 else 1
    for f in ("display_name", "bound_phone", "bound_wechat", "bound_qq"):
        if f in payload:
            setattr(u, f, str(payload[f] or ""))
    db.commit()
    db.refresh(u)
    return _user_out(u)


@router.post("/admin/users/{uid}/reset-password")
def admin_user_reset(uid: int, payload: dict, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "用户不存在")
    if u.role == "admin" and actor.role != "admin":
        raise HTTPException(403, "只有管理员能重置管理员密码")
    password = str(payload.get("password", ""))
    if not password:
        raise HTTPException(400, "新密码必填")
    u.password_hash = hash_password(password)
    db.commit()
    return {"ok": True, "message": f"已重置 {u.username} 的密码"}


@router.delete("/admin/users/{uid}")
def admin_user_delete(uid: int, admin: User = Depends(current_user), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "用户不存在")
    if u.id == admin.id:
        raise HTTPException(400, "不能删除当前登录的账号")
    if u.role == "admin" and admin.role != "admin":
        raise HTTPException(403, "只有管理员能删除管理员账号")
    if u.role == "admin":
        n = db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.active != 0)) or 0
        if n <= 1:
            raise HTTPException(400, "不能删除最后一个启用的管理员")
    # 不强删，改为停用，保留历史订单/聊天数据关联
    u.active = 0
    db.commit()
    return {"ok": True, "message": f"已停用账号 {u.username}"}
