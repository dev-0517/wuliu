# -*- coding: utf-8 -*-
"""多维数据分析：平台全站与当前用户，均支持时间范围筛选。"""
import re
from collections import Counter
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from db import get_db
from models import Branch, Driver, Order, Payment, Product, Review, User, Vehicle
from routers.ai import ask_qwen
from security import current_user

router = APIRouter(prefix="/analytics", tags=["数据分析"])

LABEL = {"pending": "待揽收", "picked": "已揽收", "transit": "运输中",
         "delivered": "已签收", "exception": "异常", "cancelled": "已取消"}


def _bj_day(dt: datetime) -> str:
    return (dt + timedelta(hours=8)).strftime("%m-%d") if dt else ""


def _days_axis(days: int) -> list[str]:
    today = (datetime.utcnow() + timedelta(hours=8)).date()
    return [(today - timedelta(days=days - 1 - i)).strftime("%m-%d") for i in range(days)]


def _goods_name(text: str) -> str:
    m = re.match(r"^(.+?)\s*[×x]\s*\d+$", (text or "").strip())
    return m.group(1).strip() if m else (text or "").strip()


def _amount_band(amount: float) -> str:
    if amount < 10:
        return "10元以下"
    if amount < 50:
        return "10-50元"
    if amount < 100:
        return "50-100元"
    return "100元以上"


def _cancel_reason(o: Order, paid_ids: set[int]) -> str:
    addr = (o.receiver_address or "").strip()
    if addr in ("1", "测试地址") or "测试" in addr:
        return "测试地址"
    if o.id in paid_ids:
        return "支付后取消"
    return "未支付超时"


def _trend(days: int, orders: list[Order], pays: list[Payment]) -> dict:
    axis = _days_axis(days)
    order_map, pay_map = Counter(), Counter()
    for o in orders:
        if o.created_at:
            order_map[_bj_day(o.created_at)] += 1
    for p in pays:
        if p.created_at:
            pay_map[_bj_day(p.created_at)] += float(p.amount or 0)
    return {
        "labels": axis,
        "orders": [order_map.get(d, 0) for d in axis],
        "amounts": [round(pay_map.get(d, 0.0), 1) for d in axis],
    }


@router.get("/overview")
def overview(days: int = Query(14, ge=1, le=180),
             user: User = Depends(current_user), db: Session = Depends(get_db)):
    """后台数据分析：一次返回全部维度，前端按标签分页展示。"""
    orders = db.scalars(select(Order)).all()
    pays = db.scalars(select(Payment)).all()
    users = db.scalars(select(User)).all()
    drivers = db.scalars(select(Driver)).all()
    vehicles = db.scalars(select(Vehicle)).all()
    products = db.scalars(select(Product)).all()
    branches = db.scalars(select(Branch)).all()
    reviews = db.scalars(select(Review)).all()

    start = datetime.utcnow() - timedelta(days=days)
    in_range = lambda r: r.created_at and r.created_at >= start
    recent_orders = [o for o in orders if in_range(o)]
    recent_pays = [p for p in pays if in_range(p)]
    paid_ids = {p.order_id for p in pays if p.status in ("paid", "approved")}

    status = dict(Counter(o.status for o in orders))
    total = len(orders)
    pay_status = dict(Counter(p.status for p in pays))
    approved_amount = sum(float(p.amount or 0) for p in pays if p.status == "approved")

    goods_count = Counter(_goods_name(o.goods) for o in orders if o.goods)
    goods_amount = Counter()
    pid_price = {p.id: float(p.price or 0) for p in products}
    for o in orders:
        m = re.search(r"#(\d+)", o.remark or "")
        if m:
            goods_amount[str(_goods_name(o.goods))] += pid_price.get(int(m.group(1)), 0.0)

    cancel_reasons = dict(Counter(_cancel_reason(o, paid_ids)
                                  for o in orders if o.status == "cancelled"))
    driver_orders = Counter(o.driver_id for o in orders if o.driver_id)
    vehicle_orders = Counter(o.vehicle_id for o in orders if o.vehicle_id)
    branch_orders = Counter(o.origin_branch_id for o in orders if o.origin_branch_id)
    branch_weight = Counter()
    for o in orders:
        if o.origin_branch_id:
            branch_weight[o.origin_branch_id] += float(o.weight_kg or 0)
    user_day = Counter(_bj_day(u.created_at) for u in users if u.created_at)

    return {
        "days": days,
        "kpi": {
            "总运单": total, "本期新增": len(recent_orders),
            "完成率": round(status.get("delivered", 0) / total * 100, 1) if total else 0,
            "取消率": round(status.get("cancelled", 0) / total * 100, 1) if total else 0,
            "总重量kg": round(sum(float(o.weight_kg or 0) for o in orders), 1),
            "支付笔数": len(pays), "支付总额": round(sum(float(p.amount or 0) for p in pays), 2),
            "已批准金额": round(approved_amount, 2),
            "客单价": round(sum(float(p.amount or 0) for p in pays) / len(pays), 2) if pays else 0,
            "待审核": pay_status.get("paid", 0),
            "用户总数": len(users), "APP用户": sum(1 for u in users if getattr(u, "account_type", "app") == "app"),
            "后台账号": sum(1 for u in users if getattr(u, "account_type", "app") == "staff"),
            "停用账号": sum(1 for u in users if getattr(u, "active", 1) == 0),
            "绑号用户": sum(1 for u in users if getattr(u, "bound_phone", "")),
            "司机总数": len(drivers), "空闲司机": sum(1 for d in drivers if d.status == "available"),
            "车辆总数": len(vehicles), "在途车辆": sum(1 for v in vehicles if v.status == "transit"),
            "车辆利用率": round(sum(1 for v in vehicles if v.status != "idle") / len(vehicles) * 100, 1) if vehicles else 0,
            "网点数": len(branches), "商品数": len(products), "上架商品": sum(1 for p in products if getattr(p, "active", 1) == 1),
            "评价数": len(reviews),
            "平均评分": round(sum(float(r.rating or 0) for r in reviews) / len(reviews), 1) if reviews else 0,
        },
        "trend": _trend(days, orders, pays),
        "order_status": [{"label": LABEL.get(k, k), "value": v, "key": k}
                         for k, v in sorted(status.items(), key=lambda x: -x[1])],
        "pay_status": [{"label": k, "value": v} for k, v in pay_status.items()],
        "pay_methods": [{"label": "支付宝" if k == "alipay" else "微信", "value": v}
                        for k, v in dict(Counter(p.method for p in pays)).items()],
        "review_sources": [{"label": "系统自动" if k == "system" else "人工", "value": v}
                           for k, v in dict(Counter(getattr(p, "review_source", "manual") or "manual"
                                                    for p in pays)).items()],
        "amount_bands": [{"label": k, "value": v}
                         for k, v in Counter(_amount_band(float(p.amount or 0)) for p in pays).items()],
        "goods_rank": [{"name": k, "orders": v, "amount": round(goods_amount.get(k, 0.0), 2)}
                       for k, v in goods_count.most_common()][:10],
        "cancel_reasons": [{"label": k, "value": v} for k, v in cancel_reasons.items()],
        "driver_rank": [{"name": d.name, "status": d.status, "orders": driver_orders.get(d.id, 0)}
                        for d in sorted(drivers, key=lambda d: -driver_orders.get(d.id, 0))],
        "vehicle_rank": [{"name": v.plate, "status": v.status, "orders": vehicle_orders.get(v.id, 0)}
                         for v in sorted(vehicles, key=lambda v: -vehicle_orders.get(v.id, 0))],
        "branch_rank": [{"name": b.name, "orders": branch_orders.get(b.id, 0),
                         "weight": round(branch_weight.get(b.id, 0.0), 1)}
                        for b in sorted(branches, key=lambda b: -branch_orders.get(b.id, 0))],
        "user_trend": {"labels": _days_axis(days),
                       "values": [user_day.get(d, 0) for d in _days_axis(days)]},
        "user_types": [{"label": "APP用户", "value": sum(1 for u in users if getattr(u, "account_type", "app") == "app")},
                       {"label": "后台账号", "value": sum(1 for u in users if getattr(u, "account_type", "app") == "staff")}],
        "review_rating": [{"label": str(k) + "星", "value": v}
                          for k, v in sorted(Counter(r.rating for r in reviews).items())],
        "recent_orders": [{
            "no": o.order_no, "goods": o.goods,
            "status": LABEL.get(o.status, o.status), "kg": float(o.weight_kg or 0),
            "to": o.receiver_address, "time": _bj_day(o.created_at),
        } for o in sorted(orders, key=lambda o: o.created_at or datetime.min, reverse=True)[:12]],
        "recent_pays": [{
            "no": db.get(Order, p.order_id).order_no if db.get(Order, p.order_id) else "",
            "amount": float(p.amount or 0), "method": "支付宝" if p.method == "alipay" else "微信",
            "status": p.status,
            "source": "系统自动" if getattr(p, "review_source", "manual") == "system" else "人工",
            "time": _bj_day(p.created_at),
        } for p in sorted(pays, key=lambda p: p.created_at or datetime.min, reverse=True)[:12]],
    }


@router.get("/mine")
def mine(days: int = Query(14, ge=1, le=180),
         user: User = Depends(current_user), db: Session = Depends(get_db)):
    """APP 数据分析：只看当前登录用户自己的快递与消费。"""
    phones = {user.username, user.bound_phone} - {""}
    conds = [or_(Order.sender_phone == p, Order.receiver_phone == p) for p in phones]
    orders = db.scalars(select(Order).where(or_(*conds))).all() if conds else []
    pays = db.scalars(select(Payment).where(Payment.user_id == user.id)).all()
    start = datetime.utcnow() - timedelta(days=days)
    recent_orders = [o for o in orders if o.created_at and o.created_at >= start]
    recent_pays = [p for p in pays if p.created_at and p.created_at >= start]

    status = dict(Counter(o.status for o in orders))
    goods = Counter(_goods_name(o.goods) for o in orders if o.goods)
    pay_status = dict(Counter(p.status for p in pays))
    amount = sum(float(p.amount or 0) for p in pays)
    paid_ids = {p.order_id for p in pays if p.status in ("paid", "approved")}

    return {
        "days": days,
        "kpi": {
            "我的运单": len(orders), "本期新增": len(recent_orders),
            "运输中": status.get("transit", 0) + status.get("picked", 0),
            "已签收": status.get("delivered", 0),
            "我的支付": len(pays), "花费合计": round(amount, 2),
            "本期花费": round(sum(float(p.amount or 0) for p in recent_pays), 2),
            "最贵一单": round(max((float(p.amount or 0) for p in pays), default=0), 2),
            "待支付": sum(1 for o in orders if o.status == "pending" and o.id not in paid_ids),
            "总重量kg": round(sum(float(o.weight_kg or 0) for o in orders), 1),
        },
        "trend": _trend(days, orders, pays),
        "order_status": [{"label": LABEL.get(k, k), "value": v, "key": k}
                         for k, v in sorted(status.items(), key=lambda x: -x[1])],
        "goods_rank": [{"name": k, "orders": v} for k, v in goods.most_common()][:8],
        "pay_status": [{"label": k, "value": v} for k, v in pay_status.items()],
        "methods": [{"label": "支付宝" if k == "alipay" else "微信", "value": v}
                    for k, v in dict(Counter(p.method for p in pays)).items()],
        "recent_orders": [{
            "no": o.order_no, "goods": o.goods, "status": LABEL.get(o.status, o.status),
            "to": o.receiver_address, "time": _bj_day(o.created_at),
        } for o in sorted(orders, key=lambda o: o.created_at or datetime.min, reverse=True)[:10]],
        "recent_pays": [{
            "no": db.get(Order, p.order_id).order_no if db.get(Order, p.order_id) else "",
            "amount": float(p.amount or 0), "method": "支付宝" if p.method == "alipay" else "微信",
            "status": p.status, "time": _bj_day(p.created_at),
        } for p in sorted(pays, key=lambda p: p.created_at or datetime.min, reverse=True)[:10]],
    }


class SummaryIn(BaseModel):
    scope: str = "platform"   # platform / mine


@router.post("/summary")
def summary(body: SummaryIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """一键 AI 分析总结：复用全站数据 + 当前用户数据，按结论/数据/建议输出。"""
    question = (
        "请根据系统实时数据，生成一份详细的平台运营分析报告："
        "整体结论、订单与取消情况、支付收入、用户增长、运力利用、商品与网点、"
        "发现的问题以及具体的改进建议。"
        if body.scope == "platform" else
        "请根据当前用户数据，生成一份详细的个人快递与消费分析报告："
        "整体结论、我的运单状态、消费金额与支付方式、常买商品、待办事项以及建议。"
    )
    return {"answer": ask_qwen(question, [], db, user)}
