import json
import os
import urllib.request
from datetime import timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from config import BASE_DIR
from db import get_db
from models import Branch, Driver, Order, Payment, User, Vehicle
from security import current_user

router = APIRouter(prefix="/ai", tags=["AI 助手"])

BASE_URL = os.getenv("DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
MODEL = os.getenv("DASHSCOPE_MODEL", "qwen-plus")
API_KEY = os.getenv("DASHSCOPE_API_KEY", "")


class AskIn(BaseModel):
    question: str
    history: list[dict] = []  # [{role, content}] 最多带最近几轮


def _overview(db: Session) -> str:
    """把当前运营数据摘要塞给 AI，让它能回答与系统数据相关的问题。"""
    by_status = dict(db.execute(select(Order.status, func.count()).group_by(Order.status)).all())
    total = sum(by_status.values())
    weight = db.scalar(select(func.coalesce(func.sum(Order.weight_kg), 0.0))) or 0
    vehicle_status = dict(db.execute(select(Vehicle.status, func.count()).group_by(Vehicle.status)).all())
    driver_status = dict(db.execute(select(Driver.status, func.count()).group_by(Driver.status)).all())
    branches = [name for (name,) in db.execute(select(Branch.name)).all()]

    # 近期具体记录只给非敏感字段，保证 AI 能报单号/状态，又不泄露他人电话地址
    recent_orders = db.scalars(
        select(Order).order_by(Order.created_at.desc()).limit(10)
    ).all()
    order_rows = [{
        "单号": o.order_no, "货物": o.goods, "状态": o.status,
        "重量kg": float(o.weight_kg or 0),
        "创建时间": (o.created_at + timedelta(hours=8)).strftime("%m-%d %H:%M") if o.created_at else "",
    } for o in recent_orders]

    vehicle_rows = [{
        "车牌": v.plate, "车型": v.model, "状态": v.status,
    } for v in db.scalars(select(Vehicle).order_by(Vehicle.id).limit(10)).all()]
    driver_rows = [{
        "姓名": d.name, "状态": d.status,
    } for d in db.scalars(select(Driver).order_by(Driver.id).limit(10)).all()]

    return json.dumps({
        "总运单": total, "各状态运单": by_status, "运输总量kg": round(float(weight), 1),
        "网点": branches,
        "车辆状态分布": vehicle_status,
        "司机状态分布": driver_status,
        "近期运单": order_rows,
        "车辆清单": vehicle_rows,
        "司机清单": driver_rows,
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


def ask_qwen(question: str, history: list[dict], db: Session, user: User | None = None) -> str:
    """通义千问问答（供 /ai/ask 与聊天页 AI 助手共用）。"""
    if not API_KEY:
        return "未配置 AI 服务（缺少 DASHSCOPE_API_KEY），请在 Backend_template/.env 中填写。"

    system = (
        "你是「智运到家」APP 的 AI 助手，既懂本平台的物流业务，也是通用智能助手。"
        "用简体中文回答，语气专业友好，回答简洁但有用。"
        "当用户问题涉及本人快递、订单、账户或平台运营数据时，必须优先依据下面提供的真实数据回答，"
        "不要编造数据；数据里没有的内容可以按常识推断并说明。"
        "当用户问的是其他领域的问题（学习、生活、编程、闲聊等）时，像普通 AI 助手一样正常回答，"
        "不要强行扯到物流或本平台，也不要说自己是物流专用助手。"
        "注意区分：下面的「系统实时数据」是平台汇总和近期运单/车辆/司机清单（不含电话地址），「当前用户数据」只属于提问的这个人，不要混为一谈。"
        "当前用户数据里还包含支付明细、待支付订单和最近收货信息，问这些时要依据它们回答。"
        "用户问「我的快递/我的订单」时只能依据当前用户数据回答；平台近期运单不属于该用户，不能说成他的订单。"
        "用户问平台运营、异常运单、运力情况时，要依据系统实时数据回答，可以说查到了后台实时数据。"
        "排版要求：用 Markdown，可用 ### 小标题、**加粗**、- 列表和 | 表格 | 让回答清晰易读，"
        "不要输出代码块。\n\n"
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
        "max_tokens": 1200,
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
