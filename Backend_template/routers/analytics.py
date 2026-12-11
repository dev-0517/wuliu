# -*- coding: utf-8 -*-
"""多维数据分析：平台全站与当前用户，均支持时间范围筛选。"""
import csv
import io
import re
from collections import Counter
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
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


def _period_bounds(days: int) -> tuple[datetime, datetime, datetime]:
    """返回 (本期起, 上期起, 现在)，用于环比；时间按 UTC，展示时 +8。"""
    now = datetime.utcnow()
    return now - timedelta(days=days), now - timedelta(days=2 * days), now


def _in_period(dt: datetime, start: datetime, end: datetime) -> bool:
    return bool(dt and start <= dt < end)


def _comparison(days: int, orders: list, pays: list, users: list) -> dict:
    cur_s, prev_s, now = _period_bounds(days)
    # 每个维度：本期 / 上期
    def pair(rows, value_fn=lambda r: 1):
        cur = sum(value_fn(r) for r in rows if _in_period(r.created_at, cur_s, now))
        prev = sum(value_fn(r) for r in rows if _in_period(r.created_at, prev_s, cur_s))
        return round(cur, 2), round(prev, 2)

    o_cur, o_prev = pair(orders)
    a_cur, a_prev = pair(pays, lambda p: float(p.amount or 0))
    u_cur, u_prev = pair(users)

    def pct(cur, prev):
        if prev == 0:
            return 100.0 if cur > 0 else 0.0
        return round((cur - prev) / prev * 100, 1)

    return {
        "days": days,
        "orders": {"cur": o_cur, "prev": o_prev, "pct": pct(o_cur, o_prev)},
        "amount": {"cur": a_cur, "prev": a_prev, "pct": pct(a_cur, a_prev)},
        "users": {"cur": u_cur, "prev": u_prev, "pct": pct(u_cur, u_prev)},
        "bars": [
            {"label": "订单数", "cur": o_cur, "prev": o_prev},
            {"label": "收入(元)", "cur": a_cur, "prev": a_prev},
            {"label": "新增用户", "cur": u_cur, "prev": u_prev},
        ],
    }


def _customer_value(users: list, pays: list, orders: list) -> dict:
    """按手机号/账号归并消费，做 RFM 简化分层：新客/活跃/沉睡/高价值。"""
    name_by_id = {u.id: (getattr(u, "bound_phone", "") or u.username or f"uid{u.id}") for u in users}
    spend = Counter()
    pay_cnt = Counter()
    for p in pays:
        who = name_by_id.get(p.user_id, "")
        if who:
            spend[who] += float(p.amount or 0)
            pay_cnt[who] += 1
    ord_cnt = Counter()
    for o in orders:
        for ph in (getattr(o, "sender_phone", ""), getattr(o, "receiver_phone", "")):
            if ph:
                ord_cnt[ph] += 1
                break

    now = datetime.utcnow()
    segments = Counter()
    detail = []
    for u in users:
        who = name_by_id.get(u.id, "")
        amount = round(spend.get(who, 0.0), 2)
        pc, oc = pay_cnt.get(who, 0), ord_cnt.get(who, 0)
        last = getattr(u, "created_at", None)
        dormant = bool(last and (now - last).days > 14)
        if amount >= 100 or pc >= 3:
            seg = "高价值"
        elif oc == 0 and pc == 0:
            seg = "未下单"
        elif dormant:
            seg = "沉睡"
        elif pc >= 1 or oc >= 1:
            seg = "活跃"
        else:
            seg = "普通"
        segments[seg] += 1
        detail.append({"name": who, "orders": oc, "pay": pc,
                       "amount": amount, "segment": seg})
    detail.sort(key=lambda x: (-x["amount"], -x["orders"]))
    return {
        "segments": [{"label": k, "value": v} for k, v in segments.most_common()],
        "top": detail[:12],
        "repeat_rate": round(sum(1 for d in detail if d["pay"] >= 2) / len(detail) * 100, 1) if detail else 0,
    }


def _alerts(orders: list, pays: list, users: list, vehicles: list, drivers: list,
            status: dict, recent_orders: list) -> dict:
    """异常预警：把需要人工关注的情况转成带等级的清单。"""
    items = []

    def add(level, title, detail):
        items.append({"level": level, "title": title, "detail": detail})

    total = len(orders) or 1
    cancel_rate = status.get("cancelled", 0) / total * 100
    if cancel_rate >= 40:
        add("high", "取消率偏高", f"已取消 {status.get('cancelled',0)} 单，占 {round(cancel_rate,1)}%，建议核查测试单与超时规则")
    if status.get("exception", 0) > 0:
        add("high", "存在异常运单", f"{status['exception']} 单处于异常状态，需人工介入处理")
    pending_pay = sum(1 for p in pays if p.status == "paid")
    if pending_pay > 0:
        add("medium", "支付待审核积压", f"{pending_pay} 笔支付等待核验，自动审核仅覆盖验签通过的记录")
    pending_order = sum(1 for o in orders if o.status == "pending")
    if pending_order > 0:
        add("medium", "待揽收订单", f"{pending_order} 单尚未揽收，超时 10 分钟未支付会自动取消")
    idle_d = sum(1 for d in drivers if getattr(d, "status", "") == "available")
    idle_v = sum(1 for v in vehicles if getattr(v, "status", "") == "idle")
    if status.get("transit", 0) > 0 and idle_d == 0:
        add("high", "司机运力耗尽", f"{status['transit']} 单在途、空闲司机 0 名，新单将超负荷派发")
    if idle_v == 0 and vehicles:
        add("medium", "车辆运力紧张", f"空闲车辆 0 辆，建议及时安排签收释放运力")
    disabled = sum(1 for u in users if getattr(u, "active", 1) == 0)
    if disabled > 0:
        add("low", "停用账号", f"{disabled} 个账号处于黑名单/停用状态，可在用户管理中查看")
    test_orders = sum(1 for o in recent_orders if (getattr(o, "to", "") or "").strip() in ("1", "测试地址"))
    if test_orders > 0:
        add("low", "测试数据未清理", f"近期有 {test_orders} 笔测试地址运单，影响取消率等真实指标")
    if not items:
        add("low", "各项指标正常", "暂未发现需要人工处理的异常")
    rank = {"high": 0, "medium": 1, "low": 2}
    items.sort(key=lambda x: rank.get(x["level"], 3))
    return {"items": items, "count": len(items),
            "high": sum(1 for x in items if x["level"] == "high")}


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

    # 商品销售总额汇总：口径与 goods_rank 一致（订单备注商品ID → 当前商品价格）
    sold_amount = sum(goods_amount.values())
    sold_list = sorted(((k, v) for k, v in goods_amount.items() if v > 0),
                       key=lambda x: -x[1])
    sold_orders = sum(v for k, v in goods_count.items() if goods_amount.get(k, 0) > 0)
    on_sale = sum(1 for p in products if getattr(p, "active", 1) == 1)
    if sold_amount > 0 and sold_list:
        top_name, top_amount = sold_list[0]
        goods_note = (
            f"累计售出 {sold_orders} 单、商品销售总额 ¥{round(sold_amount, 2)}，"
            f"最畅销「{top_name}」¥{round(top_amount, 2)}"
            f"（占 {round(top_amount / sold_amount * 100, 1)}%）；"
            f"在售 {on_sale} 款商品中 {len(sold_list)} 款产生销量。"
        )
    else:
        goods_note = "暂无商品销售记录。"
    goods_summary = {
        "total": round(sold_amount, 2),
        "sold_orders": sold_orders,
        "kinds": len(sold_list),
        "on_sale": on_sale,
        "top": [{"name": k, "amount": round(v, 2),
                 "pct": round(v / sold_amount * 100, 1) if sold_amount else 0}
                for k, v in sold_list[:5]],
        "note": goods_note,
    }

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
            "网点数": len(branches), "商品数": len(products), "上架商品": on_sale,
            "商品销售总额": round(sold_amount, 2), "售出商品数": sold_orders,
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
        "goods_summary": goods_summary,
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
        "comparison": _comparison(days, orders, pays, users),
        "customer_value": _customer_value(users, pays, orders),
        "alerts": _alerts(orders, pays, users, vehicles, drivers, status,
                          [{"to": o.receiver_address} for o in orders]),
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
        "comparison": _comparison(days, orders, pays, []),
    }


@router.get("/export")
def export(kind: str = Query("orders"), scope: str = Query("platform"),
           days: int = Query(30, ge=1, le=180),
           user: User = Depends(current_user), db: Session = Depends(get_db)):
    """CSV 导出：kind=orders|pays，scope=platform|mine。带 BOM，Excel 直接打开不乱码。"""
    start = datetime.utcnow() - timedelta(days=days)
    in_range = lambda r: r.created_at and r.created_at >= start

    if scope == "mine":
        phones = {user.username, getattr(user, "bound_phone", "")} - {""}
        conds = [or_(Order.sender_phone == p, Order.receiver_phone == p) for p in phones]
        orders = db.scalars(select(Order).where(or_(*conds))).all() if conds else []
        pays = db.scalars(select(Payment).where(Payment.user_id == user.id)).all()
    else:
        orders = db.scalars(select(Order)).all()
        pays = db.scalars(select(Payment)).all()
    orders = [o for o in orders if in_range(o)]
    pays = [p for p in pays if in_range(p)]

    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM
    w = csv.writer(buf)
    if kind == "orders":
        w.writerow(["运单号", "商品", "状态", "重量kg", "寄件人", "寄件电话", "收件人", "收件地址", "币种金额", "下单时间(北京)"])
        for o in sorted(orders, key=lambda o: o.created_at or datetime.min, reverse=True):
            amount = ""
            if o.remark:
                m = re.search(r"¥?(\d+(?:\.\d+)?)", o.remark or "")
                amount = m.group(1) if m else ""
            w.writerow([o.order_no, o.goods, LABEL.get(o.status, o.status), o.weight_kg,
                        o.sender_name, o.sender_phone, o.receiver_name, o.receiver_address,
                        amount, (o.created_at + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M") if o.created_at else ""])
        filename = f"orders_{scope}_{days}d.csv"
    elif kind == "pays":
        w.writerow(["单号", "金额", "支付方式", "状态", "审核来源", "核验说明", "支付时间(北京)"])
        for p in sorted(pays, key=lambda p: p.created_at or datetime.min, reverse=True):
            o = db.get(Order, p.order_id)
            w.writerow([o.order_no if o else "", p.amount, "支付宝" if p.method == "alipay" else "微信",
                        p.status, "系统自动" if getattr(p, "review_source", "manual") == "system" else "人工",
                        getattr(p, "review_note", "") or "",
                        (p.created_at + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M") if p.created_at else ""])
        filename = f"payments_{scope}_{days}d.csv"
    else:
        raise HTTPException(400, "kind 仅支持 orders 或 pays")

    return Response(content=buf.getvalue().encode("utf-8"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


class SummaryIn(BaseModel):
    scope: str = "platform"   # platform / mine


@router.post("/summary")
def summary(body: SummaryIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """一键 AI 分析总结：复用全站数据 + 当前用户数据，按结论/数据/建议输出。"""
    question = (
        "请根据系统实时数据，生成一份详细的平台运营分析报告："
        "整体结论、订单与取消情况、支付收入、用户增长、运力利用、商品与网点、"
        "特别要单独写出「商品销售总额」（所有商品卖出去的金额合计）、售出单数、"
        "最畅销商品及其占比，并给出商品销售总结；"
        "发现的问题以及具体的改进建议。"
        if body.scope == "platform" else
        "请根据当前用户数据，生成一份详细的个人快递与消费分析报告："
        "整体结论、我的运单状态、消费金额与支付方式、常买商品、待办事项以及建议。"
    )
    # 个人版只注入当前用户数据，禁止 AI 触碰平台全站数据
    return {"answer": ask_qwen(question, [], db, user, scope=body.scope)}
