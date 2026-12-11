# -*- coding: utf-8 -*-
"""支付审核：到账凭证可靠的订单自动通过，异常/无凭证记录保留人工处理。"""
import re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import bj_now, get_db
from models import Driver, Order, Payment, Product, Track, User, Vehicle
from security import current_user

router = APIRouter(prefix="/payments", tags=["支付审核"])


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
    # 自动派单：优先空闲司机/车辆；演示数据全部在途时也可继续接单
    if not order.driver_id:
        driver = db.scalar(select(Driver).where(Driver.status == "available")
                           .order_by(Driver.id).with_for_update())
        if not driver:
            driver = db.scalar(select(Driver).where(Driver.status != "rest")
                               .order_by(Driver.id).with_for_update())
        if driver:
            driver.status = "driving"
            order.driver_id = driver.id
    if not order.vehicle_id:
        car = db.scalar(select(Vehicle).where(Vehicle.status == "idle")
                        .order_by(Vehicle.id).with_for_update())
        if not car:
            car = db.scalar(select(Vehicle).where(Vehicle.status != "maintenance")
                            .order_by(Vehicle.id).with_for_update())
        if car:
            car.status = "transit"
            order.vehicle_id = car.id
    db.add(Track(order_id=order.id, status="picked",
                 location=order.sender_address or "智慧商城前置仓",
                 note="支付已确认，系统自动定位揽件，货物已揽收"))
    db.add(Track(order_id=order.id, status="transit",
                 location=f"{city_from} → {city_to}",
                 note=f"系统已随机定位车辆开始配送，预计 {eta['eta_time']} 送达（剩余约 {eta['remain_km']} km）"))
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
