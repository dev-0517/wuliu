from datetime import datetime
import re

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from db import get_db
from models import Driver, Order, Payment, Track, User, Vehicle
from schemas import OrderDetail, OrderIn, OrderOut, Page, StatusIn, TrackOut
from security import current_user, require_admin

router = APIRouter(prefix="/orders", tags=["运单"])

VALID_STATUS = ["pending", "picked", "transit", "delivered", "exception"]


def next_order_no(db: Session) -> str:
    today = datetime.now().strftime("%Y%m%d")
    prefix = f"WY{today}"
    count = db.scalar(select(func.count()).select_from(Order).where(Order.order_no.like(f"{prefix}%"))) or 0
    for _ in range(50):
        count += 1
        candidate = f"{prefix}{count:04d}"
        if not db.scalar(select(Order.id).where(Order.order_no == candidate)):
            return candidate
    return f"{prefix}{datetime.now().strftime('%H%M%S')}"


@router.get("", response_model=Page)
def list_orders(
    status: str = "",
    keyword: str = "",
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(current_user),
):
    stmt = select(Order)
    if status:
        stmt = stmt.where(Order.status == status)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(
            or_(
                Order.order_no.like(like),
                Order.sender_name.like(like),
                Order.receiver_name.like(like),
                Order.sender_phone.like(like),
                Order.receiver_phone.like(like),
                Order.goods.like(like),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(Order.id.desc()).offset((page - 1) * size).limit(size)
    ).all()
    return Page(total=total, items=[OrderOut.model_validate(x) for x in items])


@router.post("", response_model=OrderOut)
def create_order(payload: OrderIn, db: Session = Depends(get_db), _: User = Depends(current_user)):
    obj = Order(**payload.model_dump(), order_no=next_order_no(db))
    db.add(obj)
    db.flush()
    db.add(Track(order_id=obj.id, status="pending", location="下单网点", note="已创建运单，等待揽收"))
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/{oid}", response_model=OrderDetail)
def get_order(oid: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    obj = db.scalar(select(Order).where(Order.id == oid).options(selectinload(Order.tracks)))
    if not obj:
        raise HTTPException(404, "运单不存在")
    return OrderDetail.model_validate(obj)


@router.put("/{oid}", response_model=OrderOut)
def update_order(oid: int, payload: OrderIn, db: Session = Depends(get_db), _: User = Depends(current_user)):
    obj = db.get(Order, oid)
    if not obj:
        raise HTTPException(404, "运单不存在")
    for k, v in payload.model_dump().items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return obj


@router.post("/{oid}/status", response_model=OrderDetail)
def change_status(oid: int, payload: StatusIn, db: Session = Depends(get_db), _: User = Depends(current_user)):
    if payload.status not in VALID_STATUS:
        raise HTTPException(400, f"状态非法，可选：{'/'.join(VALID_STATUS)}")
    obj = db.scalar(select(Order).where(Order.id == oid).options(selectinload(Order.tracks)))
    if not obj:
        raise HTTPException(404, "运单不存在")
    if obj.status == "cancelled":
        raise HTTPException(409, "订单已取消，不能更新物流状态")
    # 商城单推进物流前，必须已有审核通过的收款记录（确认用户真实付款）
    if payload.status in ("picked", "transit", "delivered") and re.search(r"商城下单 #\d+", obj.remark or ""):
        approved = db.scalar(select(Payment).where(
            Payment.order_id == oid, Payment.status == "approved"))
        if not approved:
            raise HTTPException(409, "该商城订单用户尚未完成付款（支付未审核通过），不能揽收/派发，请先在「支付审核」确认收款")
    obj.status = payload.status
    # 签收后释放司机与车辆，后续订单才能继续自动派单
    if payload.status == "delivered":
        if obj.driver_id:
            driver = db.get(Driver, obj.driver_id)
            if driver:
                driver.status = "available"
        if obj.vehicle_id:
            car = db.get(Vehicle, obj.vehicle_id)
            if car:
                car.status = "idle"
        # 担保交易：签收后资金才从平台划给商家
        try:
            from routers.shop import ensure_settlement
            from routers.payments import _expected_amount
            from models import Payment as _Pay
            approved = db.scalar(select(_Pay).where(
                _Pay.order_id == obj.id, _Pay.status == "approved"))
            if approved:
                amount = float(approved.amount or 0) or _expected_amount(db, obj)
                owner_id = approved.user_id
                ensure_settlement(db, obj, owner_id, amount)
                obj.settlement_status = "settled"
                # 生成取件码（签收完成）
                if not obj.pickup_code:
                    import random
                    obj.pickup_code = "".join(random.choices("0123456789", k=6))
        except Exception:
            pass
    db.add(Track(order_id=obj.id, status=payload.status, location=payload.location, note=payload.note))
    # 通知归属用户 + 实时推送 + 签收送积分（失败不影响主流程）
    try:
        from routers.features import _notice, grant_points, STATUS_LABEL
        phones = {obj.receiver_phone, obj.sender_phone} - {""}
        owner = None
        if phones:
            owner = db.scalar(select(User).where(or_(
                *[or_(User.username == p, User.bound_phone == p) for p in phones])))
        if owner:
            label = STATUS_LABEL.get(payload.status, payload.status)
            _notice(db, owner.id, "order", f"运单状态更新：{label}",
                    f"你的运单 {obj.order_no} 已更新为「{label}」", order_id=obj.id)
            if payload.status == "delivered":
                grant_points(db, owner.id, 20, f"运单签收 {obj.order_no} +20积分")
    except Exception:
        pass
    db.commit()
    db.refresh(obj)
    return OrderDetail.model_validate(obj)


@router.get("/{oid}/tracks", response_model=list[TrackOut])
def list_tracks(oid: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    if not db.get(Order, oid):
        raise HTTPException(404, "运单不存在")
    return db.scalars(select(Track).where(Track.order_id == oid).order_by(Track.id)).all()


@router.delete("/{oid}")
def delete_order(oid: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    obj = db.get(Order, oid)
    if not obj:
        raise HTTPException(404, "运单不存在")
    db.delete(obj)
    db.commit()
    return {"ok": True}
