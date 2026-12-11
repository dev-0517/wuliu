# -*- coding: utf-8 -*-
"""增强功能：站内通知、客服满意度/在线状态、快捷回复模板、积分体系、运营监控。"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from db import bj_now, get_db
from models import (AgentRating, AgentSetting, AgentTemplate, Coupon, ErrorLog, Notification,
                    PointLog, PointOrder, Review, User)
from realtime import push
from security import current_user

router = APIRouter(tags=["增强功能"])

STATUS_LABEL = {
    "pending": "待揽收", "picked": "已揽收", "transit": "运输中",
    "delivered": "已签收", "cancelled": "已取消", "exception": "异常",
    "returning": "退货中", "refunded": "已退款",
}


def _is_staff(u: User) -> bool:
    return (getattr(u, "account_type", "app") or "app") == "staff" or getattr(u, "role", "") == "admin"


def _bj(dt):
    return (dt + timedelta(hours=8)).strftime("%m-%d %H:%M") if dt else ""


def _notice(db: Session, uid: int, ntype: str, title: str, content: str,
            order_id: int | None = None, ws: bool = True) -> Notification:
    """写一条站内通知，并尽力推 WebSocket（失败不影响落库）。"""
    n = Notification(user_id=uid, type=ntype, title=title, content=content, order_id=order_id)
    db.add(n)
    db.flush()
    if ws:
        try:
            push(uid, "notice", {"id": n.id, "type": ntype, "title": title, "content": content,
                                 "order_id": order_id})
        except Exception:  # noqa: BLE001  推送失败不影响主流程
            pass
    return n


def grant_points(db: Session, uid: int, change: int, reason: str) -> int:
    """积分变动（正得负消），返回变动后余额。供下单/评价/支付审核复用。"""
    u = db.get(User, uid)
    if not u:
        return 0
    bal = max(0, (getattr(u, "points", 0) or 0) + change)
    u.points = bal
    db.add(PointLog(user_id=uid, change=change, reason=reason[:100], balance=bal))
    db.flush()
    return bal


# ---------------- 站内通知 ----------------
@router.get("/notifications")
def list_notifications(limit: int = 50, db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)
                      .order_by(Notification.id.desc()).limit(min(limit, 100))).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, Notification.is_read == 0)) or 0
    return {"unread": unread, "items": [{
        "id": n.id, "type": n.type, "title": n.title, "content": n.content,
        "order_id": n.order_id, "is_read": n.is_read, "time": _bj(n.created_at),
    } for n in rows]}


@router.post("/notifications/read")
def read_notifications(body: dict | None = None, db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    body = body or {}
    nid = body.get("id")
    q = select(Notification).where(Notification.user_id == user.id, Notification.is_read == 0)
    if nid:
        q = q.where(Notification.id == int(nid))
    for n in db.scalars(q).all():
        n.is_read = 1
    db.commit()
    return {"ok": True}


# ---------------- 客服在线状态 ----------------
@router.get("/agent/status")
def agent_status(db: Session = Depends(get_db), _: User = Depends(current_user)):
    s = db.get(AgentSetting, 1)
    if not s:
        s = AgentSetting(id=1, online=1, notice="客服在线，请随时提问")
        db.add(s)
        db.commit()
    return {"online": bool(s.online), "notice": s.notice}


@router.post("/agent/status")
def set_agent_status(body: dict, db: Session = Depends(get_db),
                     user: User = Depends(current_user)):
    if not _is_staff(user):
        raise HTTPException(403, "仅后台账号可设置客服状态")
    s = db.get(AgentSetting, 1)
    if not s:
        s = AgentSetting(id=1)
        db.add(s)
    if "online" in body:
        s.online = 1 if body.get("online") else 0
    if "notice" in body:
        s.notice = str(body.get("notice") or "")[:200]
    db.commit()
    return {"ok": True, "online": bool(s.online), "notice": s.notice}


# ---------------- 客服满意度 ----------------
class RatingIn(BaseModel):
    message_id: int
    rating: int
    tags: str = ""


@router.post("/agent/rate")
def rate_agent(body: RatingIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not 1 <= body.rating <= 5:
        raise HTTPException(400, "评分须为 1~5")
    m = db.scalar(select(__import__("models").AiMessage).where(
        __import__("models").AiMessage.id == body.message_id,
        __import__("models").AiMessage.role == "agent"))
    if not m:
        raise HTTPException(404, "客服回复不存在")
    dup = db.scalar(select(AgentRating).where(AgentRating.message_id == body.message_id,
                                               AgentRating.user_id == user.id))
    if dup:
        dup.rating = body.rating
        dup.tags = body.tags[:200]
    else:
        db.add(AgentRating(session_id=m.session_id, message_id=body.message_id,
                           user_id=user.id, rating=body.rating, tags=body.tags[:200]))
    db.commit()
    return {"ok": True}


@router.get("/agent/ratings")
def agent_ratings(db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not _is_staff(user):
        raise HTTPException(403, "仅后台账号可查看客服评价")
    rows = db.scalars(select(AgentRating).order_by(AgentRating.id.desc()).limit(100)).all()
    avg = db.scalar(select(func.avg(AgentRating.rating))) or 0
    dist = dict(db.execute(select(AgentRating.rating, func.count()).group_by(AgentRating.rating)).all())
    return {"average": round(float(avg), 2), "total": len(rows), "distribution": dist,
            "items": [{"id": r.id, "session_id": r.session_id, "message_id": r.message_id,
                       "rating": r.rating, "tags": r.tags, "time": _bj(r.created_at)} for r in rows[:50]]}


# ---------------- 客服快捷回复模板 ----------------
@router.get("/agent/templates")
def list_templates(db: Session = Depends(get_db), _: User = Depends(current_user)):
    rows = db.scalars(select(AgentTemplate).where(AgentTemplate.enabled == 1)
                      .order_by(AgentTemplate.sort, AgentTemplate.id)).all()
    return [{"id": t.id, "title": t.title, "content": t.content} for t in rows]


@router.post("/agent/templates")
def add_template(body: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not _is_staff(user):
        raise HTTPException(403, "仅后台账号可维护快捷回复")
    title = str(body.get("title") or "").strip()
    content = str(body.get("content") or "").strip()
    if not title or not content:
        raise HTTPException(400, "标题和内容不能为空")
    t = AgentTemplate(title=title[:50], content=content[:8000],
                      sort=int(body.get("sort") or 0))
    db.add(t)
    db.commit()
    return {"id": t.id}


@router.delete("/agent/templates/{tid}")
def delete_template(tid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not _is_staff(user):
        raise HTTPException(403, "仅后台账号可维护快捷回复")
    t = db.get(AgentTemplate, tid)
    if not t:
        raise HTTPException(404, "模板不存在")
    db.delete(t)
    db.commit()
    return {"ok": True}


# ---------------- 积分体系 ----------------
@router.get("/points")
def my_points(db: Session = Depends(get_db), user: User = Depends(current_user)):
    bal = getattr(user, "points", 0) or 0
    logs = db.scalars(select(PointLog).where(PointLog.user_id == user.id)
                      .order_by(PointLog.id.desc()).limit(50)).all()
    return {"balance": bal, "items": [{
        "id": l.id, "change": l.change, "reason": l.reason,
        "balance": l.balance, "time": _bj(l.created_at)} for l in logs]}


class PointBuyIn(BaseModel):
    points: int
    amount: float | None = None


def _point_amount(points: int) -> float:
    """积分购买价：100 分 = 1 元，最少 1 元。"""
    return round(max(1, points) / 100, 2)


@router.post("/points/buy")
def buy_points(body: PointBuyIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """支付宝沙箱购买积分：生成本地订单 + 当面付二维码，回调验签后到账。"""
    import alipay_sandbox as ali
    points = int(body.points)
    if points < 100 or points > 100000:
        raise HTTPException(400, "购买积分须在 100 ~ 100000 之间")
    if not ali.configured():
        raise HTTPException(400, "支付宝沙箱未配置，请联系管理员")
    import time
    import uuid
    amount = _point_amount(points)
    order_no = "PTS" + str(int(time.time())) + uuid.uuid4().hex[:6].upper()
    order = PointOrder(order_no=order_no, user_id=user.id, points=points, amount=amount)
    db.add(order)
    db.commit()
    # 电脑网站收银台：同时提供扫码与「登录支付宝账户付款」（虚拟账号密码）
    url = ali.build_pay_url(
        order_no, amount, f"购买{points}积分",
        timestamp=bj_now().strftime("%Y-%m-%d %H:%M:%S"),
        wap=False,
    )
    return {"ok": True, "order_no": order_no, "points": points, "amount": amount, "url": url}


@router.get("/points/buy/status/{order_no}")
def point_buy_status(order_no: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """前端扫码后轮询：确认订单是否已验签到账。"""
    o = db.scalar(select(PointOrder).where(PointOrder.order_no == order_no,
                                           PointOrder.user_id == user.id))
    if not o:
        raise HTTPException(404, "订单不存在")
    return {"paid": o.status == "paid", "points": o.points, "amount": float(o.amount),
            "balance": getattr(db.get(User, user.id), "points", 0) or 0}


def record_point_paid(db: Session, order_no: str, params: dict) -> bool:
    """支付宝验签回调：幂等给积分订单到账（供 mobile.notify 复用）。"""
    o = db.scalar(select(PointOrder).where(PointOrder.order_no == order_no))
    if not o or o.status == "paid":
        return False
    o.status = "paid"
    grant_points(db, o.user_id, o.points, f"支付宝购买 {o.points} 积分")
    _notice(db, o.user_id, "system", "积分到账",
            f"支付宝沙箱支付成功，{o.points} 积分已到账")
    db.commit()
    try:
        push(o.user_id, "points", {"points": o.points, "balance": o.amount})
    except Exception:
        pass
    return True


import secrets as _secrets


def coupon_for_order(db: Session, coupon_id, user_id: int):
    """下单选券校验：归属本人、未使用、未被其他订单占用。返回券或 None。"""
    if not coupon_id:
        return None
    try:
        cid = int(coupon_id)
    except (TypeError, ValueError):
        raise HTTPException(400, "优惠券参数无效")
    c = db.get(Coupon, cid)
    if not c or c.user_id != user_id or c.status != "unused" or c.order_id is not None:
        raise HTTPException(400, "优惠券不可用或已被使用")
    return c


def mark_coupon_used(db: Session, order_id: int):
    """支付确认后核销该订单占用的券。"""
    c = db.scalar(select(Coupon).where(Coupon.order_id == order_id, Coupon.status == "unused"))
    if c:
        c.status = "used"
        c.used_at = bj_now()
        db.flush()


def release_coupon(db: Session, order_id: int):
    """订单取消/超时释放券，恢复可用。"""
    c = db.scalar(select(Coupon).where(Coupon.order_id == order_id, Coupon.status == "unused"))
    if c:
        c.order_id = None
        db.flush()


def _coupon_amount(cost_points: int) -> float:
    """100 积分 = ¥1 抵扣，向下取整到分，最低 ¥0.01。"""
    return round(max(1, cost_points) / 100, 2)


@router.get("/points/coupons")
def my_coupons(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """我的优惠券：unused=可用，used=已核销。"""
    rows = db.scalars(select(Coupon).where(Coupon.user_id == user.id)
                      .order_by(Coupon.id.desc()).limit(50)).all()
    return [{"id": c.id, "code": c.code, "amount": float(c.amount),
             "cost_points": c.cost_points, "status": c.status,
             "order_id": c.order_id, "time": _bj(c.created_at)} for c in rows]


@router.post("/points/redeem")
def redeem_points(body: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """积分兑换：扣积分并生成一张等额抵扣券（100 分 = ¥1），下单时可选用。"""
    cost = int(body.get("cost") or 100)
    if cost <= 0:
        raise HTTPException(400, "兑换积分须为正数")
    bal = getattr(user, "points", 0) or 0
    if bal < cost:
        raise HTTPException(400, f"积分不足，当前 {bal} 分")
    amount = _coupon_amount(cost)
    grant_points(db, user.id, -cost, f"兑换 ¥{amount} 优惠券 -{cost}分")
    coupon = Coupon(code="CP" + str(int(datetime.now().timestamp())) + _secrets.token_hex(3).upper(),
                    user_id=user.id, amount=amount, cost_points=cost, status="unused")
    db.add(coupon)
    n = _notice(db, user.id, "system", "兑换成功",
                f"已用 {cost} 积分兑换 ¥{amount} 优惠券，下单时可抵扣")
    db.commit()
    return {"ok": True, "balance": db.get(User, user.id).points,
            "coupon": {"id": coupon.id, "code": coupon.code, "amount": amount},
            "notice_id": n.id}


# ---------------- 运营监控 / 错误日志 ----------------
@router.get("/monitor/overview")
def monitor_overview(db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not _is_staff(user):
        raise HTTPException(403, "仅后台账号可查看监控")
    def count(model):
        try:
            return db.scalar(select(func.count()).select_from(model)) or 0
        except Exception:  # noqa: BLE001
            return -1
    from models import AiSession, Order, Payment, Product, User as U
    return {"counts": {
        "用户": count(U), "运单": count(Order), "商品": count(Product),
        "支付": count(Payment), "AI会话": count(AiSession),
        "错误日志": count(ErrorLog),
    }, "server": "FastAPI + uvicorn (HTTP/HTTPS 双端口)", "db": "MySQL 8 / SQLite(dev)"}


@router.get("/monitor/errors")
def monitor_errors(limit: int = 50, db: Session = Depends(get_db),
                   user: User = Depends(current_user)):
    if not _is_staff(user):
        raise HTTPException(403, "仅后台账号可查看日志")
    rows = db.scalars(select(ErrorLog).order_by(ErrorLog.id.desc()).limit(min(limit, 100))).all()
    return [{"id": e.id, "level": e.level, "source": e.source, "message": e.message,
             "time": _bj(e.created_at)} for e in rows]


@router.post("/monitor/errors")
def report_error(body: dict, db: Session = Depends(get_db)):
    """前端异常上报（免鉴权，供监控页演示；限长防滥用）。"""
    msg = str(body.get("message") or "")[:1000]
    if not msg:
        raise HTTPException(400, "message 不能为空")
    db.add(ErrorLog(level=str(body.get("level") or "error")[:20],
                    source=str(body.get("source") or "frontend")[:100], message=msg))
    db.commit()
    return {"ok": True}
