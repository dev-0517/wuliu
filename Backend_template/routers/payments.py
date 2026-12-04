# -*- coding: utf-8 -*-
"""管理端支付审核：用户扫码付款后生成记录，管理员批准后派发货物。"""
from datetime import datetime, timedelta, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import bj_now, get_db
from models import Order, Payment, Track, User, Vehicle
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
            "id": r.id, "order_no": o.order_no if o else "", "goods": o.goods if o else "",
            "username": u.username if u else "",
            "method": r.method, "amount": float(r.amount), "status": r.status,
            "created_at": (r.created_at + timedelta(hours=8)).strftime("%m-%d %H:%M"),
            "reviewed_at": (r.reviewed_at + timedelta(hours=8)).strftime("%m-%d %H:%M") if r.reviewed_at else "",
        })
    return out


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
        # 自动分配空闲车辆 + 司机，保证车辆追踪定位与司机排行有真实数据
        car = db.scalar(select(Vehicle).where(Vehicle.status == "idle").order_by(Vehicle.id))
        if car:
            car.status = "transit"
            order.vehicle_id = car.id
        driver = db.scalar(select(Driver).where(Driver.status == "available").order_by(Driver.id))
        if driver:
            driver.status = "driving"
            order.driver_id = driver.id
        # 自动定位揽件：根据货物发货仓生成揽收轨迹
        db.add(Track(order_id=order.id, status="picked",
                     location=order.sender_address or "智慧商城前置仓",
                     note="支付已确认，系统自动定位揽件，货物已揽收"))
        # 随机定位一个当前位置开始配送，并提供预计到达时间
        db.add(Track(order_id=order.id, status="transit",
                     location=f"{city_from} → {city_to}",
                     note=f"系统已随机定位车辆开始配送，预计 {eta['eta_time']} 送达（剩余约 {eta['remain_km']} km）"))
    db.commit()
    return {"ok": True, "message": "已批准，货物配送中"}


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
