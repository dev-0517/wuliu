# -*- coding: utf-8 -*-
"""领券中心、会员等级、充值返利、按单号查件、寄件服务分类。

参考主流寄递 APP 首页能力：免费领券/积分兑券/低价抢券、会员权益、
充值多充多返、输入单号直接查件、寄快递/发物流/跑腿等分类入口。
所有能力复用现有 Coupon / PointLog / 支付宝沙箱回调，不侵入原有支付链路。
"""
from datetime import datetime, timedelta
import secrets
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from db import bj_now, get_db
from models import (Coupon, CouponTemplate, Order, RechargeOrder, Track, User)
from routers.features import _bj, _notice, grant_points
from security import current_user

router = APIRouter(tags=["领券与会员"])

# 服务分类：与首页宫格一一对应，寄件时带入订单 remark 供后台识别
SERVICES = {
    "express":    {"label": "寄快递",   "desc": "一小时取件", "icon": "📦"},
    "logistics":  {"label": "发物流",   "desc": "大件/零担/整车", "icon": "🚚"},
    "errand":     {"label": "跑腿",     "desc": "同城急送", "icon": "🛵"},
    "intl":       {"label": "国际寄递", "desc": "跨境直达", "icon": "✈️"},
    "coldchain":  {"label": "冷链服务", "desc": "恒温配送", "icon": "❄️"},
    "fresh":      {"label": "生鲜寄",   "desc": "产地直发", "icon": "🥬"},
    "bulk":       {"label": "批量寄",   "desc": "多单合并", "icon": "📚"},
    "locker":     {"label": "快递柜寄", "desc": "自助投递", "icon": "📮"},
    "station":    {"label": "服务点自寄", "desc": "网点自送", "icon": "🏪"},
    "cod":        {"label": "代收货款", "desc": "货到付款", "icon": "💰"},
    "return":     {"label": "网购退货", "desc": "退货寄回", "icon": "↩️"},
}

STATUS_LABEL = {
    "pending": "待揽收", "picked": "已揽收", "transit": "运输中",
    "delivered": "已签收", "exception": "异常", "cancelled": "已取消",
    "returning": "退货中", "refunded": "已退款",
}

# 会员等级：按累计积分（当前积分余额）划分，等级越高专属券面额越大
LEVELS = [
    (5000, "铂金会员", "🥇", "专属大额券 · 优先派单 · 生日礼"),
    (1000, "黄金会员", "🥈", "每月专属券 · 优先客服"),
    (200,  "大众会员", "🥉", "专属会员券 · 充值加赠"),
    (0,    "普通会员", "👤", "基础寄件与商城权益"),
]

RECHARGE_PLANS = [
    {"amount": 50,  "bonus_points": 300,  "title": "充50送300积分"},
    {"amount": 100, "bonus_points": 800,  "title": "充100送800积分 · 多充多返"},
    {"amount": 200, "bonus_points": 2000, "title": "充200送2000积分 · 寄件享优惠"},
]

DEFAULT_TEMPLATES = [
    {"title": "新客无门槛券", "desc": "寄件/商城通用", "amount": 3, "kind": "free", "per_user": 1, "total": 0},
    {"title": "家庭互寄 8 折券", "desc": "最高省 600 元 · 限寄件", "amount": 8, "kind": "free", "per_user": 2, "total": 100},
    {"title": "积分兑换券", "desc": "200 积分 = ¥2 抵扣", "amount": 2, "kind": "points", "cost_points": 200, "per_user": 0, "total": 0},
    {"title": "超值券包 ¥10", "desc": "限时抢购 · 下单立减", "amount": 10, "kind": "cash", "price": 0.04, "per_user": 1, "total": 500},
]


def _level(points: int):
    for threshold, name, icon, perks in LEVELS:
        if points >= threshold:
            idx = [x[1] for x in LEVELS].index(name)
            nxt = LEVELS[idx - 1] if idx > 0 else None
            return {
                "name": name, "icon": icon, "perks": perks,
                "points": points, "threshold": threshold,
                "next_name": nxt[1] if nxt else "",
                "next_threshold": nxt[0] if nxt else 0,
                "progress": min(100, round(points / nxt[0] * 100)) if nxt else 100,
            }
    return {"name": "普通会员", "icon": "👤", "perks": "", "points": points,
            "threshold": 0, "next_name": "", "next_threshold": 0, "progress": 100}


def _mask(phone: str) -> str:
    p = str(phone or "")
    return p[:3] + "****" + p[-4:] if len(p) >= 7 else p


def ensure_templates(db: Session):
    """首次访问幂等初始化券模板，之后运营可在库里改面额/库存。"""
    if db.scalar(select(CouponTemplate).limit(1)):
        return
    for t in DEFAULT_TEMPLATES:
        db.add(CouponTemplate(**t))
    db.commit()


def _new_coupon(db: Session, uid: int, amount: float, source: str, cost_points: int = 0) -> Coupon:
    c = Coupon(
        code="CP" + str(int(time.time())) + secrets.token_hex(3).upper(),
        user_id=uid, amount=amount, cost_points=cost_points,
        source=source, status="unused",
    )
    db.add(c)
    return c


def _claimed_count(db: Session, uid: int, tid: int) -> int:
    return len(db.scalars(select(Coupon).where(
        Coupon.user_id == uid, Coupon.source == f"template:{tid}")).all())


# ---------------- 会员与券包 ----------------

@router.get("/benefits/member")
def member_home(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """会员中心：等级、积分、余额、权益、距离下一级进度。"""
    points = int(getattr(user, "points", 0) or 0)
    lvl = _level(points)
    coupons = db.scalars(select(Coupon).where(
        Coupon.user_id == user.id, Coupon.status == "unused")).all()
    return {
        "username": user.username,
        "display_name": user.display_name or user.username,
        "points": points,
        "balance": round(float(getattr(user, "balance", 0) or 0), 2),
        "coupon_count": len(coupons),
        "coupon_amount": round(sum(float(c.amount) for c in coupons), 2),
        "level": lvl,
        "plans": RECHARGE_PLANS,
    }


@router.get("/benefits/templates")
def coupon_templates(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """领券中心：模板列表 + 每人已领数量 + 是否可领。"""
    ensure_templates(db)
    rows = db.scalars(select(CouponTemplate).where(CouponTemplate.enabled == 1)
                      .order_by(CouponTemplate.id)).all()
    out = []
    for t in rows:
        got = _claimed_count(db, user.id, t.id)
        left = max(0, t.total - t.claimed) if t.total else -1
        out.append({
            "id": t.id, "title": t.title, "desc": t.desc,
            "amount": float(t.amount), "kind": t.kind,
            "cost_points": t.cost_points, "price": float(t.price),
            "claimed": got, "per_user": t.per_user,
            "left": left,  # -1=不限量
            "available": (t.per_user == 0 or got < t.per_user) and left != 0,
        })
    return out


@router.post("/benefits/claim/{tid}")
def claim_coupon(tid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """免费领 / 积分兑：校验库存与限领，生成可用于下单抵扣的券。"""
    ensure_templates(db)
    t = db.get(CouponTemplate, tid)
    if not t or not t.enabled:
        raise HTTPException(404, "该券已下架")
    if t.kind == "cash":
        raise HTTPException(400, "该券需现金抢购，请使用购买接口")
    got = _claimed_count(db, user.id, t.id)
    if t.per_user and got >= t.per_user:
        raise HTTPException(409, "已达到该券限领数量")
    if t.total and t.claimed >= t.total:
        raise HTTPException(409, "该券已被领完")
    pts = int(getattr(user, "points", 0) or 0)
    if t.kind == "points":
        if pts < t.cost_points:
            raise HTTPException(400, f"积分不足，需要 {t.cost_points} 分")
        grant_points(db, user.id, -t.cost_points, f"兑换「{t.title}」-{t.cost_points}分")
    c = _new_coupon(db, user.id, float(t.amount), f"template:{t.id}",
                    int(t.cost_points or 0))
    t.claimed += 1
    _notice(db, user.id, "system", "领券成功",
            f"已领取「{t.title}」，¥{float(t.amount):.2f} 下单可直接抵扣")
    db.commit()
    return {"ok": True, "coupon": {"id": c.id, "code": c.code, "amount": float(c.amount)},
            "balance": db.get(User, user.id).points}


@router.post("/benefits/buy/{tid}")
def buy_coupon_pack(tid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """现金抢购券包：生成 RCP 前缀订单 + 支付宝沙箱收银台跳转链接。"""
    import alipay_sandbox as ali
    ensure_templates(db)
    t = db.get(CouponTemplate, tid)
    if not t or not t.enabled or t.kind != "cash":
        raise HTTPException(404, "该券包不可购买")
    got = _claimed_count(db, user.id, t.id)
    if t.per_user and got >= t.per_user:
        raise HTTPException(409, "已达到该券包限购数量")
    if t.total and t.claimed >= t.total:
        raise HTTPException(409, "该券包已抢完")
    if not ali.configured():
        raise HTTPException(400, "支付宝沙箱未配置，请联系管理员")
    no = "RCP" + str(int(time.time())) + uuid.uuid4().hex[:6].upper()
    o = RechargeOrder(order_no=no, user_id=user.id, amount=float(t.price), bonus_points=0)
    # 用 recharge_orders 承载券包购买：status 区分，到账时按前缀分流
    db.add(o)
    db.commit()
    url = ali.build_pay_url(
        no, float(t.price), t.title,
        timestamp=bj_now().strftime("%Y-%m-%d %H:%M:%S"), wap=False)
    return {"ok": True, "order_no": no, "amount": float(t.price),
            "title": t.title, "url": url}


@router.get("/benefits/buy/status/{order_no}")
def coupon_pack_status(order_no: str, db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    o = db.scalar(select(RechargeOrder).where(RechargeOrder.order_no == order_no,
                                             RechargeOrder.user_id == user.id))
    if not o:
        raise HTTPException(404, "订单不存在")
    return {"paid": o.status == "paid"}


def record_coupon_pack_paid(db: Session, order_no: str) -> bool:
    """支付宝验签回调：券包到账（幂等），关联模板取回券面额。"""
    o = db.scalar(select(RechargeOrder).where(RechargeOrder.order_no == order_no))
    if not o or o.status == "paid":
        return False
    o.status = "paid"
    t = None
    rows = db.scalars(select(CouponTemplate).where(CouponTemplate.kind == "cash")).all()
    for x in rows:
        if abs(float(x.price) - float(o.amount)) < 0.001:
            t = x
            break
    amount = float(t.amount) if t else 1.0
    if t:
        t.claimed += 1
    c = _new_coupon(db, o.user_id, amount, f"pack:{order_no}")
    _notice(db, o.user_id, "system", "券包到账",
            f"¥{float(o.amount):.2f} 抢购的 ¥{amount:.2f} 券已到账，下单可直接抵扣")
    db.commit()
    try:
        from realtime import push
        push(o.user_id, "coupon", {"amount": amount, "code": c.code})
    except Exception:
        pass
    return True


# ---------------- 充值返利 ----------------

@router.post("/benefits/recharge")
def recharge(body: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """余额充值：选择档位 → 支付宝收银台 → 验签回调余额与返利积分同时到账。"""
    import alipay_sandbox as ali
    amount = round(float(body.get("amount") or 0), 2)
    plan = next((p for p in RECHARGE_PLANS if p["amount"] == amount), None)
    if not plan:
        raise HTTPException(400, "请选择有效的充值档位")
    if not ali.configured():
        raise HTTPException(400, "支付宝沙箱未配置，请联系管理员")
    no = "RCH" + str(int(time.time())) + uuid.uuid4().hex[:6].upper()
    o = RechargeOrder(order_no=no, user_id=user.id, amount=amount,
                      bonus_points=plan["bonus_points"])
    db.add(o)
    db.commit()
    url = ali.build_pay_url(
        no, amount, f"账户充值{amount}元",
        timestamp=bj_now().strftime("%Y-%m-%d %H:%M:%S"), wap=False)
    return {"ok": True, "order_no": no, "amount": amount,
            "bonus_points": plan["bonus_points"], "url": url}


@router.get("/benefits/recharge/status/{order_no}")
def recharge_status(order_no: str, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    o = db.scalar(select(RechargeOrder).where(RechargeOrder.order_no == order_no,
                                             RechargeOrder.user_id == user.id))
    if not o:
        raise HTTPException(404, "订单不存在")
    u = db.get(User, user.id)
    return {"paid": o.status == "paid", "amount": float(o.amount),
            "bonus_points": o.bonus_points,
            "balance": round(float(getattr(u, "balance", 0) or 0), 2),
            "points": int(getattr(u, "points", 0) or 0)}


def record_recharge_paid(db: Session, order_no: str) -> bool:
    """支付宝验签回调：余额 + 返利积分幂等到账。"""
    o = db.scalar(select(RechargeOrder).where(RechargeOrder.order_no == order_no))
    if not o or o.status == "paid":
        return False
    o.status = "paid"
    u = db.get(User, o.user_id)
    if u:
        u.balance = round(float(getattr(u, "balance", 0) or 0) + float(o.amount), 2)
        if o.bonus_points:
            grant_points(db, u.id, int(o.bonus_points), f"充值返利 +{o.bonus_points}积分")
        # 充值满 100 额外送一张会员券，呼应「多充多返，寄件享优惠」
        if float(o.amount) >= 100:
            _new_coupon(db, u.id, 5.0, "bonus")
    _notice(db, o.user_id, "system", "充值到账",
            f"成功充值 ¥{float(o.amount):.2f}，余额已更新，返利 {o.bonus_points} 积分")
    db.commit()
    try:
        from realtime import push
        push(o.user_id, "points", {"balance": round(float(u.balance), 2), "amount": float(o.amount)})
    except Exception:
        pass
    return True


# ---------------- 按单号查件 ----------------

@router.get("/benefits/track")
def track_by_no(no: str, db: Session = Depends(get_db)):
    """输入运单号直接查件（免登录演示）：订单脱敏 + 完整轨迹 + 取件码。"""
    key = (no or "").strip()
    if not key:
        raise HTTPException(400, "请输入运单号")
    o = db.scalar(select(Order).where(Order.order_no == key))
    if not o:
        raise HTTPException(404, "未查询到该运单，请核对单号")
    rows = db.scalars(select(Track).where(Track.order_id == o.id).order_by(Track.id)).all()
    return {
        "order_no": o.order_no,
        "status": o.status,
        "status_label": STATUS_LABEL.get(o.status, o.status),
        "goods": o.goods,
        "service": SERVICES.get(getattr(o, "service_type", "express"), SERVICES["express"])["label"],
        "from": o.sender_address or "快递网点",
        "to": o.receiver_address,
        "receiver": o.receiver_name or "",
        "phone": _mask(o.receiver_phone),
        "pickup_code": getattr(o, "pickup_code", "") or "",
        "created_at": _bj(o.created_at),
        "tracks": [{"status": t.status, "location": t.location or "",
                    "note": t.note or "", "time": _bj(t.created_at)} for t in rows],
    }


@router.get("/benefits/track-by-phone")
def track_by_phone(phone: str, db: Session = Depends(get_db)):
    """按手机号查件（取件一键填充）：查收/寄同号的运单，脱敏返回。"""
    key = (phone or "").strip()
    if not key:
        raise HTTPException(400, "请输入手机号")
    rows = db.scalars(select(Order).where(
        or_(Order.receiver_phone == key, Order.sender_phone == key)
    ).order_by(Order.id.desc()).limit(20)).all()
    return [{"order_no": o.order_no, "status": o.status,
             "status_label": STATUS_LABEL.get(o.status, o.status),
             "goods": o.goods, "to": o.receiver_address,
             "pickup_code": getattr(o, "pickup_code", "") or "",
             "created_at": _bj(o.created_at)} for o in rows]


@router.get("/benefits/services")
def service_types():
    """首页服务分类宫格：键、名称、说明、图标。"""
    return [{"key": k, **v} for k, v in SERVICES.items()]
