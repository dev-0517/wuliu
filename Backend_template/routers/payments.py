# -*- coding: utf-8 -*-
from datetime import timedelta
"""管理端支付审核：用户扫码付款后生成记录，管理员批准后派发货物。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import bj_now, get_db
from models import Driver, Order, Payment, Track, User, Vehicle
from security import current_user

router = APIRouter(prefix="/payments", tags=["支付审核"])


def _admin(user: User) -> User:
    # 演示系统：登录用户均可查看/审核支付（个人注册账号也能走通全流程）
    return user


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
            "created_at": (r.created_at + timedelta(hours=8)).strftime("%m-%d %H:%M"),
            # reviewed_at 用 bj_now() 存的是北京时间，无需再 +8
            "reviewed_at": r.reviewed_at.strftime("%m-%d %H:%M") if r.reviewed_at else "",
        })
    return out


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
            "created_at": (rec.created_at + timedelta(hours=8)).strftime("%m-%d %H:%M") if rec.created_at else "",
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
    _admin(user)
    rec = db.get(Payment, pid)
    if not rec:
        raise HTTPException(404, "支付记录不存在")
    if rec.status != "paid":
        raise HTTPException(409, "该记录已处理过")
    order = db.get(Order, rec.order_id)
    # 用户已取消订单：支付记录自动驳回，后台与用户状态同步
    if order and order.status == "cancelled":
        rec.status = "rejected"
        rec.reviewed_at = bj_now()
        db.commit()
        return {"ok": True, "message": "该订单已被用户取消，支付记录已自动驳回"}
    rec.status = "approved"
    rec.reviewed_at = bj_now()
    if order:
        from routers.map import _eta, route_of
        city_from, city_to = route_of(order)
        eta = _eta(city_from, city_to, 0.12)
        order.status = "transit"    # 审核通过 → 自动开始配送
        # 审核通过自动派单：优先空闲司机/车辆；演示数据全部在途时也可继续接单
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
        # 自动定位揽件：根据货物发货仓生成揽收轨迹
        db.add(Track(order_id=order.id, status="picked",
                     location=order.sender_address or "智慧商城前置仓",
                     note="支付已确认，系统自动定位揽件，货物已揽收"))
        # 随机定位一个当前位置开始配送，并提供预计到达时间
        db.add(Track(order_id=order.id, status="transit",
                     location=f"{city_from} → {city_to}",
                     note=f"系统已随机定位车辆开始配送，预计 {eta['eta_time']} 送达（剩余约 {eta['remain_km']} km）"))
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
    db.commit()
    return {"ok": True, "message": "已驳回"}
