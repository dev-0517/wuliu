# -*- coding: utf-8 -*-
"""购物车、地址簿、售后与担保结算——补齐标准网购流程的后半段。"""
import json
import re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from db import bj_now, get_db
from models import (Address, AfterSale, Cart, Notification, Order, Payment,
                    Product, Settlement, User)
from security import current_user, require_admin

router = APIRouter(prefix="/shop", tags=["购物流程"])


def _product_out(p: Product) -> dict:
    return {"id": p.id, "name": p.name, "emoji": p.emoji, "desc": p.desc,
            "price": float(p.price), "color": p.color, "stock": int(p.stock or 0),
            "sales": int(getattr(p, "sales", 0) or 0), "image": p.image}


def _bj(dt):
    return (dt + timedelta(hours=8)).strftime("%m-%d %H:%M") if dt else ""


# ==================== 购物车 ====================
@router.get("/cart")
def cart_list(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Cart).where(Cart.user_id == user.id).order_by(Cart.id.desc())).all()
    items = []
    total = 0.0
    for c in rows:
        p = db.get(Product, c.product_id)
        if not p:
            continue
        subtotal = round(float(p.price) * c.quantity, 2)
        if c.selected:
            total += subtotal
        items.append({"id": c.id, "product_id": c.product_id, "quantity": c.quantity,
                      "spec": c.spec, "selected": int(c.selected),
                      "name": p.name, "image": p.image, "emoji": p.emoji,
                      "price": float(p.price), "stock": int(p.stock or 0),
                      "subtotal": subtotal})
    return {"items": items, "total": round(total, 2),
            "count": sum(i["quantity"] for i in items if i["selected"])}


@router.post("/cart")
def cart_add(payload: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    try:
        pid = int(payload.get("product_id") or 0)
    except (TypeError, ValueError):
        pid = 0
    p = db.get(Product, pid)
    if not p or int(getattr(p, "active", 1)) != 1:
        raise HTTPException(404, "商品不存在或已下架")
    try:
        qty = int(payload.get("quantity") or 1)
    except (TypeError, ValueError):
        qty = 1
    qty = max(1, min(qty, 99))
    spec = str(payload.get("spec", "") or "")[:60]
    # 同商品同规格合并数量
    row = db.scalar(select(Cart).where(Cart.user_id == user.id, Cart.product_id == pid, Cart.spec == spec))
    if row:
        row.quantity = min(99, row.quantity + qty)
        row.selected = 1
    else:
        row = Cart(user_id=user.id, product_id=pid, quantity=qty, spec=spec, selected=1)
        db.add(row)
    db.commit()
    return {"ok": True, "id": row.id, "quantity": row.quantity,
            "message": "已加入购物车"}


@router.put("/cart/{cid}")
def cart_update(cid: int, payload: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.scalar(select(Cart).where(Cart.id == cid, Cart.user_id == user.id))
    if not row:
        raise HTTPException(404, "购物车条目不存在")
    if "quantity" in payload:
        try:
            row.quantity = max(1, min(int(payload["quantity"]), 99))
        except (TypeError, ValueError):
            pass
    if "selected" in payload:
        row.selected = 1 if payload["selected"] else 0
    if "spec" in payload:
        row.spec = str(payload["spec"] or "")[:60]
    db.commit()
    return {"ok": True}


@router.delete("/cart/{cid}")
def cart_delete(cid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.scalar(select(Cart).where(Cart.id == cid, Cart.user_id == user.id))
    if not row:
        raise HTTPException(404, "购物车条目不存在")
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.post("/cart/clear")
def cart_clear(db: Session = Depends(get_db), user: User = Depends(current_user)):
    for row in db.scalars(select(Cart).where(Cart.user_id == user.id)).all():
        db.delete(row)
    db.commit()
    return {"ok": True}


@router.post("/cart/checkout")
def cart_checkout(payload: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """购物车批量下单：勾选条目逐个生成商城订单，扣库存、锁券，返回订单列表供逐个支付。"""
    import re as _re
    from routers.mobile import _create_order, SHIP_FROM_NAME, SHIP_FROM_ADDRESS, CONTACT_PHONE
    import random

    receiver_name = str(payload.get("receiver_name", "")).strip()
    receiver_phone = str(payload.get("receiver_phone", "")).strip()
    addr = str(payload.get("address", "")).strip()
    if not receiver_name or not addr:
        raise HTTPException(400, "请填写收货人和地址")
    if not _re.fullmatch(r"1[3-9]\d{9}", receiver_phone):
        raise HTTPException(400, "请填写正确的11位手机号")

    def coord(key):
        try:
            v = float(payload.get(key))
            return v if -180 <= v <= 180 else None
        except (TypeError, ValueError):
            return None

    rows = db.scalars(select(Cart).where(Cart.user_id == user.id, Cart.selected == 1)).all()
    if not rows:
        raise HTTPException(400, "请先勾选要结算的商品")

    from models import Branch
    first = db.scalar(select(Branch).order_by(Branch.id))

    # 一张券只用于首单（按金额最大优先），其余订单原价
    from routers.features import coupon_for_order
    coupon = coupon_for_order(db, payload.get("coupon_id"), user.id)

    orders = []
    for idx, c in enumerate(rows):
        p = db.get(Product, c.product_id)
        if not p:
            continue
        qty = max(1, int(c.quantity or 1))
        if int(getattr(p, "stock", 999) or 0) < qty:
            raise HTTPException(409, f"「{p.name}」库存不足，仅剩 {p.stock} 件")
        use_coupon = coupon if idx == 0 else None
        discount = float(use_coupon.amount) if use_coupon else 0.0
        goods = f"{p.name} ×{qty}" + (f"（{c.spec}）" if c.spec else "")
        o = _create_order(
            db,
            sender_name="智慧商城仓库", sender_phone="10086",
            sender_address=SHIP_FROM_NAME + " · " + SHIP_FROM_ADDRESS,
            receiver_name=receiver_name, receiver_phone=receiver_phone, receiver_address=addr,
            origin_branch_id=first.id if first else None,
            origin_lng=coord("origin_lng"), origin_lat=coord("origin_lat"),
            dest_lng=coord("dest_lng"), dest_lat=coord("dest_lat"),
            goods=goods, quantity=qty, spec=c.spec or "",
            weight_kg=round(random.uniform(0.5, 3.0), 2),
            remark=f"商城下单 #{p.id}",
        )
        p.stock = int(getattr(p, "stock", 0) or 0) - qty
        p.sales = int(getattr(p, "sales", 0) or 0) + qty
        if use_coupon:
            o.coupon_id = use_coupon.id
            o.coupon_discount = discount
            use_coupon.order_id = o.id
        db.delete(c)
        payable = round(max(0.01, float(p.price) * qty - discount), 2)
        orders.append({"order_id": o.id, "order_no": o.order_no, "goods": goods,
                       "amount": payable, "quantity": qty})
    db.commit()
    return {"ok": True, "orders": orders, "contact_phone": CONTACT_PHONE,
            "message": f"已生成 {len(orders)} 笔订单，请完成支付"}


# ==================== 地址簿 ====================
@router.get("/addresses")
def address_list(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Address).where(Address.user_id == user.id)
                      .order_by(Address.is_default.desc(), Address.id.desc())).all()
    return [{
        "id": a.id, "label": a.label, "receiver_name": a.receiver_name, "phone": a.phone,
        "address": a.address, "lng": float(a.lng) if a.lng is not None else None,
        "lat": float(a.lat) if a.lat is not None else None,
        "is_default": int(a.is_default), "masked_phone": (a.phone[:3] + "****" + a.phone[-4:]) if len(a.phone) == 11 else a.phone,
    } for a in rows]


@router.post("/addresses")
def address_create(payload: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    name = str(payload.get("receiver_name", "")).strip()
    phone = str(payload.get("phone", "")).strip()
    addr = str(payload.get("address", "")).strip()
    if not name or not addr:
        raise HTTPException(400, "请填写收货人和地址")
    if not re.fullmatch(r"1[3-9]\d{9}", phone):
        raise HTTPException(400, "请填写正确的11位手机号")
    is_default = 1 if payload.get("is_default") else 0
    if is_default:
        _clear_default(db, user.id)
    a = Address(user_id=user.id, label=str(payload.get("label", "家") or "家")[:20],
                receiver_name=name, phone=phone, address=addr,
                lng=payload.get("lng"), lat=payload.get("lat"), is_default=is_default)
    db.add(a)
    db.commit()
    db.refresh(a)
    return {"ok": True, "id": a.id}


@router.put("/addresses/{aid}")
def address_update(aid: int, payload: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = db.scalar(select(Address).where(Address.id == aid, Address.user_id == user.id))
    if not a:
        raise HTTPException(404, "地址不存在")
    for field in ("label", "receiver_name", "phone", "address", "lng", "lat"):
        if field in payload:
            setattr(a, field, payload[field])
    if payload.get("is_default"):
        _clear_default(db, user.id)
        a.is_default = 1
    db.commit()
    return {"ok": True}


@router.delete("/addresses/{aid}")
def address_delete(aid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = db.scalar(select(Address).where(Address.id == aid, Address.user_id == user.id))
    if not a:
        raise HTTPException(404, "地址不存在")
    db.delete(a)
    db.commit()
    return {"ok": True}


@router.post("/addresses/{aid}/default")
def address_set_default(aid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = db.scalar(select(Address).where(Address.id == aid, Address.user_id == user.id))
    if not a:
        raise HTTPException(404, "地址不存在")
    _clear_default(db, user.id)
    a.is_default = 1
    db.commit()
    return {"ok": True}


def _clear_default(db: Session, user_id: int):
    for row in db.scalars(select(Address).where(Address.user_id == user_id, Address.is_default == 1)).all():
        row.is_default = 0


# ==================== 售后 ====================
def _eligible_orders(db: Session, user: User):
    phones = {user.username, user.bound_phone} - {""}
    if not phones:
        return []
    rows = db.scalars(select(Order).where(or_(
        *[or_(Order.receiver_phone == p, Order.sender_phone == p) for p in phones])
    )).all()
    return [o for o in rows if o.status in ("delivered", "transit", "picked")]


@router.get("/aftersales/eligible")
def aftersale_eligible(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """可申请售后的订单（已签收/运输中）。"""
    return [{"id": o.id, "order_no": o.order_no, "goods": o.goods, "status": o.status,
             "created_at": _bj(o.created_at)} for o in _eligible_orders(db, user)]


@router.post("/aftersales")
def aftersale_create(payload: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    try:
        oid = int(payload.get("order_id") or 0)
    except (TypeError, ValueError):
        oid = 0
    order = db.get(Order, oid)
    if not order:
        raise HTTPException(404, "订单不存在")
    phones = {user.username, user.bound_phone} - {""}
    if order.receiver_phone not in phones and order.sender_phone not in phones:
        raise HTTPException(403, "只能对自己的订单申请售后")
    if order.status not in ("delivered", "transit", "picked"):
        raise HTTPException(409, "该订单当前状态不支持售后")
    kind = str(payload.get("kind", "refund"))
    if kind not in ("refund", "return", "exchange"):
        raise HTTPException(400, "售后类型仅支持退款/退货退款/换货")
    reason = str(payload.get("reason", "")).strip()
    if not reason:
        raise HTTPException(400, "请填写售后原因")
    dup = db.scalar(select(AfterSale).where(AfterSale.order_id == oid,
                                            AfterSale.status.notin_(["rejected"])))
    if dup:
        raise HTTPException(409, "该订单已有处理中的售后申请")
    # 退款金额 = 实付金额（含券抵扣后）
    amount = 0.0
    m = re.search(r"#(\d+)", order.remark or "")
    if m:
        p = db.get(Product, int(m.group(1)))
        if p:
            qty = max(1, int(getattr(order, "quantity", 1) or 1))
            disc = float(getattr(order, "coupon_discount", 0) or 0)
            amount = round(max(0.01, float(p.price) * qty - disc), 2)
    images = payload.get("images") or []
    if isinstance(images, str):
        images = [images]
    rec = AfterSale(order_id=oid, user_id=user.id, kind=kind, reason=reason[:300],
                    amount=amount, images=json.dumps([str(u) for u in images if u], ensure_ascii=False))
    db.add(rec)
    from routers.features import _notice
    _notice(db, user.id, "order", "售后申请已提交",
            f"订单 {order.order_no} 的售后申请已提交，客服将尽快处理", order_id=oid)
    db.commit()
    db.refresh(rec)
    return {"ok": True, "id": rec.id, "amount": amount, "message": "售后申请已提交"}


@router.get("/aftersales")
def aftersale_mine(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(AfterSale).where(AfterSale.user_id == user.id)
                      .order_by(AfterSale.id.desc()).limit(50)).all()
    return [{
        "id": r.id, "order_id": r.order_id, "kind": r.kind, "reason": r.reason,
        "amount": float(r.amount), "status": r.status, "handle_note": r.handle_note,
        "images": _load_images(r.images), "created_at": _bj(r.created_at),
        "order_no": (db.get(Order, r.order_id).order_no if db.get(Order, r.order_id) else ""),
    } for r in rows]


def _load_images(raw: str) -> list:
    if not raw:
        return []
    try:
        v = json.loads(raw)
        return v if isinstance(v, list) else []
    except Exception:
        return []


@router.post("/aftersales/{sid}/cancel")
def aftersale_cancel(sid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    r = db.scalar(select(AfterSale).where(AfterSale.id == sid, AfterSale.user_id == user.id))
    if not r:
        raise HTTPException(404, "售后单不存在")
    if r.status != "pending":
        raise HTTPException(409, "该售后单已处理，无法撤回")
    db.delete(r)
    db.commit()
    return {"ok": True}


# ==================== 后台售后审核 / 担保结算 ====================
@router.get("/admin/aftersales")
def admin_aftersales(status: str = "", db: Session = Depends(get_db), _: User = Depends(current_user)):
    stmt = select(AfterSale)
    if status:
        stmt = stmt.where(AfterSale.status == status)
    rows = db.scalars(stmt.order_by(AfterSale.id.desc()).limit(100)).all()
    out = []
    for r in rows:
        order = db.get(Order, r.order_id)
        u = db.get(User, r.user_id)
        out.append({
            "id": r.id, "order_id": r.order_id,
            "order_no": order.order_no if order else "", "goods": order.goods if order else "",
            "username": u.username if u else "", "buyer": (u.display_name or u.username) if u else "",
            "kind": r.kind, "reason": r.reason, "amount": float(r.amount),
            "status": r.status, "handle_note": r.handle_note,
            "images": _load_images(r.images), "created_at": _bj(r.created_at),
            "handled_at": _bj(r.handled_at),
        })
    return out


@router.post("/admin/aftersales/{sid}/review")
def admin_aftersale_review(sid: int, payload: dict, db: Session = Depends(get_db), _: User = Depends(current_user)):
    """售后审核：通过=退款/逆向物流；驳回=恢复原状。"""
    r = db.get(AfterSale, sid)
    if not r:
        raise HTTPException(404, "售后单不存在")
    if r.status != "pending":
        raise HTTPException(409, "该售后单已处理")
    action = payload.get("action")
    note = str(payload.get("note", "")).strip()[:300]
    order = db.get(Order, r.order_id)
    from routers.features import _notice, grant_points
    if action == "approve":
        r.status = "approved"
        r.handle_note = note or "售后申请已通过"
        r.handled_at = bj_now()
        if order:
            # 逆向物流：生成退货/退款轨迹；换货重新发货
            if r.kind in ("return", "exchange"):
                order.status = "returning"
                from models import Track
                db.add(Track(order_id=order.id, status="returning",
                             location=order.receiver_address or "",
                             note=f"售后通过：{'退货退款' if r.kind == 'return' else '换货'}，快递员将上门取件"))
            # 担保结算资金退回
            settle = db.scalar(select(Settlement).where(Settlement.order_id == order.id))
            if settle:
                settle.status = "refunded"
            order.settlement_status = "refunded"
            _notice(db, r.user_id, "order", "售后已通过",
                    f"订单 {order.order_no} 售后已通过：{r.handle_note}", order_id=order.id)
    elif action == "reject":
        r.status = "rejected"
        r.handle_note = note or "售后申请已驳回"
        r.handled_at = bj_now()
        _notice(db, r.user_id, "order", "售后被驳回",
                f"订单售后申请被驳回：{r.handle_note}", order_id=r.order_id)
    else:
        raise HTTPException(400, "action 须为 approve 或 reject")
    db.commit()
    return {"ok": True, "status": r.status, "message": r.handle_note}


@router.post("/admin/aftersales/{sid}/complete")
def admin_aftersale_complete(sid: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    """售后完成：退款到账/换货完成，订单状态归为已退款。"""
    r = db.get(AfterSale, sid)
    if not r or r.status != "approved":
        raise HTTPException(409, "仅已通过的售后可标记完成")
    r.status = "completed"
    r.handled_at = bj_now()
    order = db.get(Order, r.order_id)
    if order:
        order.status = "refunded"
        from models import Track
        db.add(Track(order_id=order.id, status="refunded",
                     location=order.receiver_address or "",
                     note="退货已入库质检，退款已原路退回"))
        from routers.features import _notice
        _notice(db, r.user_id, "order", "退款已完成",
                f"订单 {order.order_no} 的退款 ¥{float(r.amount):.2f} 已退回原支付账户", order_id=order.id)
    db.commit()
    return {"ok": True, "message": "售后已完成，退款已退回"}


@router.get("/admin/settlements")
def admin_settlements(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """担保交易结算台账：签收后结算，退款后标记退回。"""
    rows = db.scalars(select(Settlement).order_by(Settlement.id.desc()).limit(100)).all()
    out = []
    for s in rows:
        order = db.get(Order, s.order_id)
        out.append({
            "id": s.id, "order_id": s.order_id,
            "order_no": order.order_no if order else "", "goods": order.goods if order else "",
            "amount": float(s.amount), "status": s.status,
            "created_at": _bj(s.created_at), "settled_at": _bj(s.settled_at),
        })
    return out


def ensure_settlement(db: Session, order: Order, user_id: int, amount: float):
    """订单签收时由 payments/orders 调用：创建担保结算记录。"""
    existing = db.scalar(select(Settlement).where(Settlement.order_id == order.id))
    if existing:
        return existing
    s = Settlement(order_id=order.id, user_id=user_id, amount=amount,
                   status="settled", settled_at=bj_now())
    db.add(s)
    db.flush()
    return s
