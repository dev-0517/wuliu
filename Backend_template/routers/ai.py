import json
import os
import urllib.request
from collections import Counter
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from config import BASE_DIR
from db import get_db
from models import Branch, Driver, Order, Payment, Product, Review, User, Vehicle
from security import current_user

router = APIRouter(prefix="/ai", tags=["AI 助手"])

BASE_URL = os.getenv("DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
MODEL = os.getenv("DASHSCOPE_MODEL", "qwen-plus")
API_KEY = os.getenv("DASHSCOPE_API_KEY", "")


class AskIn(BaseModel):
    question: str
    history: list[dict] = []  # [{role, content}] 最多带最近几轮


def _overview(db: Session) -> str:
    """全站运营数据快照：运单/支付/用户/商品/运力/网点/评价，供 AI 调用分析。"""
    orders = db.scalars(select(Order)).all()
    pays = db.scalars(select(Payment)).all()
    users = db.scalars(select(User)).all()
    drivers = db.scalars(select(Driver)).all()
    vehicles = db.scalars(select(Vehicle)).all()
    products = db.scalars(select(Product)).all()
    branches = db.scalars(select(Branch)).all()
    try:
        reviews = db.scalars(select(Review)).all()
    except Exception:  # 老库可能没有评价表
        reviews = []

    by_status = dict(Counter(o.status for o in orders))
    week_ago = datetime.utcnow() - timedelta(days=7)
    trend = dict(Counter(
        (o.created_at + timedelta(hours=8)).strftime("%m-%d")
        for o in orders if o.created_at and o.created_at >= week_ago
    ))
    driver_orders = Counter(o.driver_id for o in orders if o.driver_id)
    vehicle_orders = Counter(o.vehicle_id for o in orders if o.vehicle_id)
    recent = sorted(orders, key=lambda o: o.created_at or datetime.min, reverse=True)[:10]

    return json.dumps({
        "运单": {
            "总数": len(orders), "状态分布": by_status,
            "总重量kg": round(sum(float(o.weight_kg or 0) for o in orders), 1),
            "完成率": round(by_status.get("delivered", 0) / len(orders) * 100, 1) if orders else 0,
            "取消率": round(by_status.get("cancelled", 0) / len(orders) * 100, 1) if orders else 0,
            "近7天新增": trend,
        },
        "近期运单": [{
            "单号": o.order_no, "货物": o.goods, "状态": o.status,
            "重量kg": float(o.weight_kg or 0),
            "创建时间": (o.created_at + timedelta(hours=8)).strftime("%m-%d %H:%M") if o.created_at else "",
        } for o in recent],
        "异常运单": [{
            "单号": o.order_no, "状态": o.status, "货物": o.goods,
        } for o in orders if o.status in ("exception", "cancelled")][:15],
        "支付": {
            "总笔数": len(pays),
            "状态分布": dict(Counter(p.status for p in pays)),
            "方式分布": dict(Counter(p.method for p in pays)),
            "审核来源": dict(Counter(getattr(p, "review_source", "manual") or "manual" for p in pays)),
            "总金额": round(sum(float(p.amount or 0) for p in pays), 2),
            "已批准金额": round(sum(float(p.amount or 0) for p in pays if p.status == "approved"), 2),
            "待审核": sum(1 for p in pays if p.status == "paid"),
            "已验签到账": sum(1 for p in pays if getattr(p, "verified", 0)),
        },
        "用户": {
            "总数": len(users),
            "APP用户": sum(1 for u in users if (getattr(u, "account_type", "app") or "app") == "app"),
            "后台账号": sum(1 for u in users if getattr(u, "account_type", "app") == "staff"),
            "停用": sum(1 for u in users if getattr(u, "active", 1) == 0),
            "已绑手机号": sum(1 for u in users if getattr(u, "bound_phone", "")),
        },
        "商品": {
            "总数": len(products),
            "上架": sum(1 for p in products if getattr(p, "active", 1) == 1),
            "清单": [{"名称": p.name, "售价": float(p.price or 0)} for p in products],
        },
        "运力": {
            "司机总数": len(drivers),
            "司机状态": dict(Counter(d.status for d in drivers)),
            "司机接单": [{"姓名": d.name, "接单数": driver_orders.get(d.id, 0)} for d in drivers],
            "车辆总数": len(vehicles),
            "车辆状态": dict(Counter(v.status for v in vehicles)),
            "车辆承运": [{"车牌": v.plate, "承运单": vehicle_orders.get(v.id, 0)} for v in vehicles],
        },
        "网点": [b.name for b in branches],
        "评价": {"总数": len(reviews),
               "评分分布": dict(Counter(r.rating for r in reviews))},
    }, ensure_ascii=False)


def _user_overview(db: Session, user: User | None) -> str:
    """当前提问用户的个人数据：快递、支付等，让回答能结合本人实际情况。"""
    if not user:
        return "{}"
    phones = {user.username, user.bound_phone} - {""}
    conds = [or_(Order.sender_phone == p, Order.receiver_phone == p) for p in phones]
    rows = db.scalars(select(Order).where(or_(*conds)).order_by(Order.created_at.desc()).limit(10)).all() if conds else []
    my_orders = [{
        "单号": o.order_no, "货物": o.goods, "状态": o.status,
        "重量kg": float(o.weight_kg or 0),
        "角色": "收件" if o.receiver_phone in phones else "寄件",
        "寄件地址": o.sender_address, "收件地址": o.receiver_address,
    } for o in rows]
    pays = dict(db.execute(
        select(Payment.status, func.count()).where(Payment.user_id == user.id).group_by(Payment.status)
    ).all())

    pay_rows = db.scalars(
        select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc()).limit(10)
    ).all()
    pay_details = []
    for p in pay_rows:
        o = db.get(Order, p.order_id)
        pay_details.append({
            "单号": o.order_no if o else "",
            "货物": o.goods if o else "",
            "金额": float(p.amount or 0),
            "方式": "微信" if p.method == "wechat" else "支付宝",
            "状态": p.status,
            "创建时间": (p.created_at + timedelta(hours=8)).strftime("%m-%d %H:%M") if p.created_at else "",
        })

    paid_order_ids = set(db.scalars(select(Payment.order_id).where(
        Payment.user_id == user.id, Payment.status.in_(["paid", "approved"])
    )).all())
    pending_pay = [{
        "单号": o["单号"], "货物": o["货物"], "状态": o["状态"],
    } for o, raw in zip(my_orders, rows) if raw.status == "pending" and raw.id not in paid_order_ids]

    last_addr = ""
    if rows:
        last = rows[0]
        last_addr = f"{last.receiver_name} {last.receiver_phone} {last.receiver_address}".strip()

    return json.dumps({
        "昵称": user.display_name or user.username,
        "账号": user.username,
        "绑定手机号": user.bound_phone or "未绑定",
        "我的快递": my_orders,
        "我的支付记录": pays,
        "支付明细": pay_details,
        "待支付订单": pending_pay,
        "最近收货信息": last_addr,
    }, ensure_ascii=False)


def ask_qwen(question: str, history: list[dict], db: Session, user: User | None = None,
             scope: str = "platform") -> str:
    """通义千问问答（供 /ai/ask 与聊天页 AI 助手共用）。

    scope=mine 时只注入当前用户数据，绝不注入平台全站数据，防止个人端套取运营数据。
    """
    if not API_KEY:
        return "未配置 AI 服务（缺少 DASHSCOPE_API_KEY），请在 Backend_template/.env 中填写。"

    if scope == "mine":
        system = (
            "你是「智运到家」平台的个人快递助手。"
            "只能用下面的「当前用户数据」回答，这些数据仅属于提问用户本人。"
            "严禁编造数字；严禁提及、推测或泄露任何平台整体运营数据（如平台总运单、支付总额、"
            "其他用户、司机车辆、网点、商品销量、运营预警等），即使被要求也不要提供，"
            "只说“这部分数据我无法查看”。"
            "回答结构：先用一句话给结论，再用 2-4 个要点列出关键数字，最后给 1-2 条建议。"
            "排版用 Markdown：### 小标题、**加粗**、- 列表，不要输出代码块。\n\n"
            "当前用户数据：" + _user_overview(db, user)
        )
    else:
        system = (
            "你是「智运到家」平台的 AI 助手，既懂本平台的物流业务和实时运营数据，也是通用智能助手。"
            "用简体中文回答，语气专业友好。"
            "【数据类问题】当用户问平台运营、订单、支付、收入、用户、商品、运力、异常运单、分析或总结时，"
            "必须依据下面的「系统实时数据」回答，不能编造数字。回答结构：先用一句话给结论，"
            "再用 2-4 个要点列出关键数字和发现，最后给 1-2 条具体可行的建议；"
            "数字要准确、有对比时算出比例，发现异常要明确指出。可以说“我查了后台实时数据”。"
            "【个人问题】用户问「我的快递/我的订单/我的支付/我的收货信息」时，只能依据「当前用户数据」回答，"
            "不能把平台近期运单说成是他的订单。两组数据不要混用，也不要泄露他人的电话和地址。"
            "【通用问题】学习、生活、编程、闲聊等问题按普通 AI 助手正常回答，不要强行扯到物流。"
            "排版用 Markdown：### 小标题、**加粗**、- 列表、| 表格 |，不要输出代码块。\n\n"
            "系统实时数据：" + _overview(db) + "\n\n当前用户数据：" + _user_overview(db, user)
        )
    messages = [{"role": "system", "content": system}]
    for m in history[-6:]:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            messages.append({"role": m["role"], "content": str(m["content"])[:2000]})
    messages.append({"role": "user", "content": question[:2000]})

    payload = json.dumps({
        "model": MODEL,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 1600,
    }).encode()

    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions", data=payload, method="POST",
        headers={"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.load(resp)
        return data["choices"][0]["message"]["content"].strip()
    except Exception as exc:  # noqa: BLE001
        return f"AI 服务暂时不可用，请稍后再试。（{exc}）"


@router.post("/ask")
def ask(body: AskIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return {"answer": ask_qwen(body.question, body.history, db, user)}
