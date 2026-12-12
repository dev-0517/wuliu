# -*- coding: utf-8 -*-
"""支付审核：到账凭证可靠的订单自动通过，异常/无凭证记录保留人工处理。"""
import random
import re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import bj_now, get_db
from models import Branch, Driver, Order, Payment, Product, Track, User, Vehicle
from security import current_user

router = APIRouter(prefix="/payments", tags=["支付审核"])

URGENCY_LABEL = {"normal": "普通", "urgent": "加急", "critical": "特急"}


def order_distance_km(order: Order) -> float:
    """发货地到收货地距离：优先真实经纬度，回退城市表。"""
    from routers.map import CITY_COORDS, CITY_DISTANCE_KM, _haversine_km, route_of
    city_from, city_to = route_of(order)
    if order.origin_lng is not None and order.origin_lat is not None and \
       order.dest_lng is not None and order.dest_lat is not None:
        return round(_haversine_km(float(order.origin_lng), float(order.origin_lat),
                                   float(order.dest_lng), float(order.dest_lat)), 1)
    return float(CITY_DISTANCE_KM.get(tuple(sorted((city_from, city_to))), 200))


def decide_carrier(urgency: str, weight: float, distance_km: float) -> tuple[str, str]:
    """按着急程度 + 距离 + 重量自动分配承运商，返回（承运商, 理由）。
    三档各自判断，不再一刀切：
      特急：小件(≤20kg)一律顺丰保时效；超重大件才走邮政；
      加急：同城(≤150km)且小件走顺丰当日达；跨城/大件走邮政覆盖广；
      普通：一律邮政，成本优先。
    """
    label = URGENCY_LABEL.get(urgency, "普通")
    if urgency == "critical":
        if weight <= 20:
            return "顺丰", f"特急件 · {weight:g}kg · 约{int(distance_km)}km，时效第一选顺丰"
        return "邮政", f"特急大件 · {weight:g}kg，顺丰大件受限选邮政"
    if urgency == "urgent":
        if distance_km <= 150 and weight <= 20:
            return "顺丰", f"加急件 · 同城约{int(distance_km)}km · {weight:g}kg，选顺丰当日达"
        return "邮政", f"加急件 · 约{int(distance_km)}km · {weight:g}kg，跨城/大件选邮政覆盖广"
    return "邮政", f"普通件 · 约{int(distance_km)}km · {weight:g}kg，成本优先选邮政"


def _driver_coord(db: Session, d: Driver) -> tuple[float, float]:
    """司机实时位置优先；未上报则用所属网点城市坐标兜底。"""
    from routers.map import CITY_COORDS
    if d.lng is not None and d.lat is not None:
        return float(d.lng), float(d.lat)
    if d.branch_id:
        b = db.get(Branch, d.branch_id)
        if b:
            return CITY_COORDS.get(b.city, (120.15, 30.28))
    return list(CITY_COORDS.values())[d.id % len(CITY_COORDS)]


def assign_nearest_driver(db: Session, order: Order) -> str:
    """就近派单：按司机实时/网点位置距发货地排序，选最近的空闲司机。返回派单说明。"""
    from routers.map import CITY_COORDS, _haversine_km, route_of
    city_from, _ = route_of(order)
    base = CITY_COORDS.get(city_from, (120.15, 30.28))
    olng = float(order.origin_lng) if order.origin_lng is not None else base[0]
    olat = float(order.origin_lat) if order.origin_lat is not None else base[1]
    pool = db.scalars(select(Driver).where(Driver.status == "available").with_for_update()).all()
    if not pool:
        pool = db.scalars(select(Driver).where(Driver.status != "rest").with_for_update()).all()
    if not pool:
        return "暂无空闲司机，等待调度"
    pool.sort(key=lambda d: _haversine_km(olng, olat, *_driver_coord(db, d)))
    chosen = pool[0]
    dist = round(_haversine_km(olng, olat, *_driver_coord(db, chosen)), 1)
    chosen.status = "driving"
    order.driver_id = chosen.id
    pos_source = "实时位置" if (chosen.lng is not None and chosen.lat is not None) else "网点位置"
    return f"就近派 {chosen.name}（{pos_source}距发货地约 {dist}km）"


def _admin(user: User) -> User:
    # 演示系统：登录用户均可查看/审核支付（个人注册账号也能走通全流程）
    return user


def _expected_amount(db: Session, order: Order) -> float:
    """商城单应付 = 商品价格（remark #pid）- 优惠券抵扣。"""
    m = re.search(r"#(\d+)", order.remark or "")
    p = db.get(Product, int(m.group(1))) if m else None
    if not p:
        return 0.0
    discount = float(getattr(order, "coupon_discount", 0) or 0)
    qty = max(1, int(getattr(order, "quantity", 1) or 1))
    return round(max(0.01, float(p.price) * qty - discount), 2)


def _approve(db: Session, rec: Payment, order: Order | None, source: str, note: str) -> None:
    """批准并派单，人工审核与自动审核共用同一套发货逻辑。"""
    rec.status = "approved"
    rec.reviewed_at = bj_now()
    rec.review_source = source
    rec.review_note = note
    if not order:
        return
    from routers.map import _eta, route_of
    city_from, city_to = route_of(order)
    eta = _eta(city_from, city_to, 0.12)
    order.status = "transit"    # 审核通过 → 自动开始配送
    # 生成驿站/快递柜取件码（派发时即生成，用户可在快递详情查看）
    if not getattr(order, "pickup_code", ""):
        import random
        order.pickup_code = "".join(random.choices("0123456789", k=6))
    # 智能派单：按承运商规则 + 司机实时/网点位置就近派单
    if not getattr(order, "carrier", "") or not getattr(order, "dispatch_note", ""):
        dist = order_distance_km(order)
        carrier, reason = decide_carrier(
            getattr(order, "urgency", "normal") or "normal",
            float(order.weight_kg or 1), dist)
        if not getattr(order, "carrier", ""):
            order.carrier = carrier
        if not getattr(order, "dispatch_note", ""):
            order.dispatch_note = reason
    if not order.driver_id:
        note = assign_nearest_driver(db, order)
        order.dispatch_note = (getattr(order, "dispatch_note", "") + "；" + note)[:200]
    if not order.vehicle_id:
        pool = db.scalars(select(Vehicle).where(Vehicle.status == "idle").with_for_update()).all()
        if not pool:
            pool = db.scalars(select(Vehicle).where(Vehicle.status != "maintenance").with_for_update()).all()
        if pool:
            car = random.choice(pool)
            car.status = "transit"
            order.vehicle_id = car.id
    db.add(Track(order_id=order.id, status="picked",
                 location=order.sender_address or "智慧商城前置仓",
                 note="支付已确认，系统自动定位揽件，货物已揽收"))
    db.add(Track(order_id=order.id, status="transit",
                 location=f"{city_from} → {city_to}",
                 note=f"{order.carrier or '邮政'}已接单 · {getattr(order, 'dispatch_note', '')}；预计 {eta['eta_time']} 送达（剩余约 {eta['remain_km']} km）"))
    # 通知用户 + 下单送积分（失败不影响审核主流程）
    try:
        from routers.features import _notice, grant_points
        uid = rec.user_id
        if uid:
            _notice(db, uid, "order", "支付已确认，正在派发",
                    f"订单 {order.order_no} 已确认收款，货物已揽收并开始配送", order_id=order.id)
            grant_points(db, uid, int(float(rec.amount or 0)), f"商城下单 {order.order_no} 消费送积分")
    except Exception:
        pass


def auto_review_one(db: Session, rec: Payment) -> tuple[bool, str]:
    """自动核验一笔待审核支付：只有支付宝验签到账且各项一致才放行。"""
    if rec.status != "paid":
        return False, ""
    order = db.get(Order, rec.order_id)
    note = ""
    changed = False
    if not order:
        note = "关联订单不存在，需人工核实"
    elif order.status == "cancelled":
        note = "订单已取消，系统自动驳回"
        rec.status = "rejected"
        rec.review_source = "system"
        changed = True
    elif not rec.verified:
        note = "无到账核验凭证（静态收款码），需人工核实"
    elif rec.method != "alipay":
        note = f"{rec.method} 支付暂不支持自动核验"
    else:
        expected = _expected_amount(db, order)
        amount = float(rec.amount or 0)
        if expected <= 0:
            note = "订单无可核验应付金额"
        elif abs(amount - expected) > 0.01:
            note = f"到账 ¥{amount} 与应付 ¥{expected} 不符"
        elif not (order.receiver_name and order.receiver_phone and order.receiver_address):
            note = "收货信息不完整"
        else:
            buyer = db.get(User, rec.user_id)
            if buyer and buyer.active is not None and int(buyer.active) == 0:
                note = "支付账号已停用"
            else:
                _approve(db, rec, order, "system",
                         "支付宝到账已验签，金额与订单一致，系统自动通过")
                return True, rec.review_note
    if changed or note != (rec.review_note or ""):
        rec.review_note = note
        if changed:
            rec.reviewed_at = bj_now()
        db.commit()
    return changed, note


def run_auto_review(db: Session) -> int:
    """扫描待审核记录，能自动核验的直接通过，返回本次自动处理数。"""
    changed = 0
    for rec in db.scalars(select(Payment).where(Payment.status == "paid")).all():
        ok, _ = auto_review_one(db, rec)
        changed += int(ok)
    return changed


@router.get("")
def payments_list(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Payment).order_by(Payment.created_at.desc()).limit(100)).all()
    out = []
    for r in rows:
        o = db.get(Order, r.order_id)
        u = db.get(User, r.user_id)
        out.append({
            "id": r.id, "order_id": o.id if o else None,
            "order_no": o.order_no if o else "", "goods": o.goods if o else "",
            "username": u.username if u else "",
            "buyer_name": (u.display_name or u.username) if u else "",
            "buyer_phone": (u.bound_phone or u.username) if u else "",
            "receiver_name": o.receiver_name if o else "",
            "receiver_phone": o.receiver_phone if o else "",
            "receiver_address": o.receiver_address if o else "",
            "driver_id": o.driver_id if o else None,
            "method": r.method, "amount": float(r.amount or 0), "status": r.status,
            "verified": int(getattr(r, "verified", 0) or 0),
            "review_source": getattr(r, "review_source", "manual") or "manual",
            "review_note": getattr(r, "review_note", "") or "",
            "created_at": (r.created_at + timedelta(hours=8)).strftime("%m-%d %H:%M"),
            # reviewed_at 用 bj_now() 存的是北京时间，无需再 +8
            "reviewed_at": r.reviewed_at.strftime("%m-%d %H:%M") if r.reviewed_at else "",
        })
    return out


@router.post("/auto-review")
def auto_review(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """后台页面定时调用：新到账的订单无需人工点批准。"""
    return {"ok": True, "processed": run_auto_review(db)}


@router.get("/{pid}/detail")
def payment_detail(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """支付审核卡片展开：查看下单人、收货信息与派单结果。"""
    _admin(user)
    rec = db.get(Payment, pid)
    if not rec:
        raise HTTPException(404, "支付记录不存在")
    order = db.get(Order, rec.order_id)
    buyer = db.get(User, rec.user_id)
    driver = db.get(Driver, order.driver_id) if order and order.driver_id else None
    vehicle = db.get(Vehicle, order.vehicle_id) if order and order.vehicle_id else None
    return {
        "payment": {
            "id": rec.id, "method": rec.method, "amount": float(rec.amount or 0),
            "status": rec.status,
            "verified": int(getattr(rec, "verified", 0) or 0),
            "review_source": getattr(rec, "review_source", "manual") or "manual",
            "review_note": getattr(rec, "review_note", "") or "",
            "created_at": (rec.created_at + timedelta(hours=8)).strftime("%m-%d %H:%M") if rec.created_at else "",
            "reviewed_at": rec.reviewed_at.strftime("%m-%d %H:%M") if rec.reviewed_at else "",
        },
        "buyer": {
            "id": buyer.id if buyer else None,
            "username": buyer.username if buyer else "",
            "display_name": (buyer.display_name or buyer.username) if buyer else "",
            "phone": (buyer.bound_phone or buyer.username) if buyer else "",
        },
        "order": {
            "id": order.id if order else None,
            "order_no": order.order_no if order else "",
            "goods": order.goods if order else "",
            "weight_kg": float(order.weight_kg or 0) if order else 0,
            "status": order.status if order else "",
            "receiver_name": order.receiver_name if order else "",
            "receiver_phone": order.receiver_phone if order else "",
            "receiver_address": order.receiver_address if order else "",
            "sender_address": order.sender_address if order else "",
        },
        "driver": {"id": driver.id, "name": driver.name, "phone": driver.phone} if driver else None,
        "vehicle": {"id": vehicle.id, "plate": vehicle.plate, "model": vehicle.model} if vehicle else None,
    }


@router.post("/{pid}/approve")
def approve(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """人工兜底：自动核验未通过的记录由管理员/操作员核实后处理。"""
    _admin(user)
    rec = db.get(Payment, pid)
    if not rec:
        raise HTTPException(404, "支付记录不存在")
    if rec.status != "paid":
        raise HTTPException(409, "该记录已处理过")
    order = db.get(Order, rec.order_id)
    if order and order.status == "cancelled":
        rec.status = "rejected"
        rec.reviewed_at = bj_now()
        rec.review_source = "system"
        rec.review_note = "订单已被用户取消，系统自动驳回"
        db.commit()
        return {"ok": True, "message": "该订单已被用户取消，支付记录已自动驳回"}
    _approve(db, rec, order, "manual", f"{user.username} 人工审核通过")
    db.commit()
    driver = db.get(Driver, order.driver_id) if order and order.driver_id else None
    car = db.get(Vehicle, order.vehicle_id) if order and order.vehicle_id else None
    if driver:
        msg = f"已批准，已自动派单给 {driver.name}" + (f"（{car.plate}）" if car else "") + "，货物配送中"
    else:
        msg = "已批准，当前暂无可用司机，请稍后在司机管理中安排"
    return {"ok": True, "message": msg, "driver_id": driver.id if driver else None}


@router.post("/{pid}/reject")
def reject(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _admin(user)
    rec = db.get(Payment, pid)
    if not rec:
        raise HTTPException(404, "支付记录不存在")
    if rec.status != "paid":
        raise HTTPException(409, "该记录已处理过")
    rec.status = "rejected"
    rec.reviewed_at = bj_now()
    rec.review_source = "manual"
    rec.review_note = f"{user.username} 人工驳回"
    db.commit()
    return {"ok": True, "message": "已驳回"}
