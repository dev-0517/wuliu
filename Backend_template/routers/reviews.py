# -*- coding: utf-8 -*-
"""商品/司机评价与商品下单统计。"""
import re
from datetime import timedelta
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from db import get_db
from models import Driver, Order, Payment, Product, Review, User
from security import current_user

router = APIRouter(tags=["评价"])


def _mask_name(name: str) -> str:
    if not name:
        return "匿名用户"
    if len(name) == 11 and name.isdigit():
        return name[:3] + "****" + name[-4:]
    return name if len(name) <= 2 else name[0] + "**"


def _review_out(r: Review, db: Session) -> dict:
    u = db.get(User, r.user_id)
    o = db.get(Order, r.order_id)
    import json as _json
    images = []
    if getattr(r, "images", ""):
        try:
            images = _json.loads(r.images)
        except Exception:
            images = []
    return {
        "id": r.id,
        "order_id": r.order_id,
        "order_no": o.order_no if o else "",
        "target_type": r.target_type,
        "target_id": r.target_id,
        "reviewer": _mask_name((u.display_name or u.username) if u else ""),
        "rating": r.rating,
        "positive": r.rating >= 4,
        "content": r.content,
        "images": images,
        "created_at": (r.created_at + timedelta(hours=8)).strftime("%m-%d %H:%M") if r.created_at else "",
    }


@router.post("/reviews/upload")
async def review_upload(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(current_user)):
    """带图评价上传：存到 static/uploads/review，返回可访问 URL。"""
    from pathlib import Path
    import uuid
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".jpg", ".jpeg", ".png", ".gif", ".webp"):
        raise HTTPException(400, f"图片类型不支持：{ext or '无'}")
    data = await file.read(6 * 1024 * 1024 + 1)
    if len(data) > 6 * 1024 * 1024:
        raise HTTPException(400, "图片不能超过6MB")
    d = Path(__file__).resolve().parent.parent / "static" / "uploads" / "review"
    d.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    (d / name).write_bytes(data)
    return {"ok": True, "url": f"/static/uploads/review/{name}"}


@router.get("/mobile/products/{pid}/stats")
def product_stats(pid: int, db: Session = Depends(get_db)):
    product = db.get(Product, pid)
    if not product:
        raise HTTPException(404, "商品不存在")
    # 精确匹配商城备注，避免 #1 误匹配 #10
    order_count = db.scalar(select(func.count()).select_from(Order).where(
        Order.remark == f"商城下单 #{pid}", Order.status != "cancelled")) or 0
    rows = db.scalars(select(Review).where(
        Review.target_type == "product", Review.target_id == pid
    ).order_by(Review.id.desc()).limit(30)).all()
    ratings = [r.rating for r in rows]
    return {
        "order_count": order_count,
        "review_count": len(ratings),
        "average_rating": round(sum(ratings) / len(ratings), 1) if ratings else 0,
        "reviews": [_review_out(r, db) for r in rows],
    }


@router.get("/reviews")
def list_reviews(target_type: str = "", target_id: int = 0, order_id: int = 0,
                 db: Session = Depends(get_db)):
    stmt = select(Review)
    if target_type:
        stmt = stmt.where(Review.target_type == target_type)
    if target_id:
        stmt = stmt.where(Review.target_id == target_id)
    if order_id:
        stmt = stmt.where(Review.order_id == order_id)
    rows = db.scalars(stmt.order_by(Review.id.desc()).limit(100)).all()
    return [_review_out(r, db) for r in rows]


@router.post("/reviews")
def create_review(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    order_id = int(payload.get("order_id") or 0)
    target_type = str(payload.get("target_type") or "")
    target_id = int(payload.get("target_id") or 0)
    rating = int(payload.get("rating") or 5)
    content = str(payload.get("content") or "").strip()[:500]
    if target_type not in ("product", "driver"):
        raise HTTPException(400, "评价类型仅支持商品或司机")
    if not 1 <= rating <= 5:
        raise HTTPException(400, "评分必须为 1~5 分")
    if not content:
        raise HTTPException(400, "请填写评价内容")

    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(404, "订单不存在")
    phones = {user.username, user.bound_phone} - {""}
    if order.receiver_phone not in phones and order.sender_phone not in phones:
        raise HTTPException(403, "只能评价自己的订单")

    paid = db.scalar(select(Payment).where(
        Payment.order_id == order.id, Payment.status.in_(["paid", "approved"])))
    if order.status not in ("picked", "transit", "delivered") and not paid:
        raise HTTPException(409, "订单完成支付后才能评价")

    if target_type == "product":
        m = re.search(r"#(\d+)", order.remark or "")
        if not m or int(m.group(1)) != target_id:
            raise HTTPException(400, "该订单与商品不匹配")
        if not db.get(Product, target_id):
            raise HTTPException(404, "商品不存在")
    else:
        if not db.get(Driver, target_id):
            raise HTTPException(404, "司机不存在")
        if order.driver_id != target_id:
            raise HTTPException(400, "该订单不是这位司机承运")
        if order.status not in ("transit", "delivered"):
            raise HTTPException(409, "货物运输中或签收后才能评价司机")

    dup = db.scalar(select(Review).where(
        Review.order_id == order.id, Review.target_type == target_type, Review.target_id == target_id))
    if dup:
        raise HTTPException(409, "该订单已经评价过")
    import json as _json
    images = payload.get("images") or []
    if isinstance(images, str):
        images = [images]
    images = [_json.dumps(x, ensure_ascii=False).strip('"') for x in images if x][:9]
    rec = Review(order_id=order.id, user_id=user.id, target_type=target_type,
                 target_id=target_id, rating=rating, content=content,
                 images=_json.dumps(images, ensure_ascii=False))
    db.add(rec)
    # 评价送积分（失败不影响评价）
    try:
        from routers.features import grant_points
        grant_points(db, user.id, 10, f"评价{target_type} +10积分")
    except Exception:
        pass
    db.commit()
    db.refresh(rec)
    return {"ok": True, "review": _review_out(rec, db), "points": getattr(user, "points", 0)}
