import base64
import io
import json
import os
import uuid
from pathlib import Path
import alipay_sandbox as ali
import math
import random
import re
import time
from datetime import datetime, timedelta
from urllib.parse import parse_qsl, urlencode

import qrcode
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from db import bj_now, get_db
from models import Branch, Driver, Order, Payment, Product, Track, User, Vehicle
from routers.orders import next_order_no
from schemas import OrderDetail, TrackOut
from security import current_user

router = APIRouter(prefix="/mobile", tags=["用户端APP"])

# 寄件服务分类显示名（与首页宫格一致）
SERVICES = {
    "express": "寄快递", "logistics": "发物流", "errand": "跑腿",
    "intl": "国际寄递", "coldchain": "冷链服务", "fresh": "生鲜寄",
    "bulk": "批量寄", "locker": "快递柜寄", "station": "服务点自寄",
    "cod": "代收货款", "return": "网购退货",
}

# 商城订单对外展示的联系电话（演示统一号码，后台可在 .env 覆盖）
CONTACT_PHONE = "18135723304"
# 商城发货仓：详情页与地图发货地展示，前端按此地址调高德 Geocoder 取真实坐标
SHIP_FROM_NAME = "智运商城·杭州前置仓"
SHIP_FROM_ADDRESS = "浙江省杭州市萧山区物流大道1号"
# 后台上传的商品图片/轮播图目录
ADMIN_UPLOAD_DIR = Path(__file__).resolve().parent.parent / "static" / "uploads" / "admin"
ADMIN_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}

CITY_COORDS = {
    "杭州": (120.15, 30.28),
    "上海": (121.47, 31.23),
    "南京": (118.78, 32.06),
    "北京": (116.40, 39.90),
    "广州": (113.26, 23.13),
    "深圳": (114.06, 22.54),
    "成都": (104.07, 30.67),
    "武汉": (114.31, 30.60),
    "西安": (108.94, 34.34),
    "重庆": (106.55, 29.56),
    "苏州": (120.62, 31.30),
    "宁波": (121.55, 29.87),
}
STATUS_LABEL = {
    "pending": "待揽收",
    "picked": "已揽收",
    "transit": "运输中",
    "delivered": "已签收",
    "exception": "异常",
    "cancelled": "已取消",
    "returning": "退货中",
    "refunded": "已退款",
}

# 商城单待支付超时（秒），超时自动取消
PAY_TIMEOUT_SEC = 600

DEMO_PRODUCTS = [
    {"name": "智能快递柜月卡", "emoji": "🗄️", "desc": "专属格口随时取件", "price": 9.9, "color": "#e0f2fe", "image": "/static/products/p1.jpg",
     "detail": "智能快递柜月卡是面向社区用户的自助取件服务卡，开通后一个月内可享受专属格口优先分配。\n\n快件到达网点后直接入柜，系统自动发送取件码到您的手机，24 小时随时取件，不怕错过派送电话。适合上班族和学生党，再也不用为快递放门口丢失而担心。"},
    {"name": "加厚气泡膜 10m", "emoji": "🧼", "desc": "寄快递防震必备", "price": 12.5, "color": "#fef9c3", "image": "/static/products/p2.jpg",
     "detail": "加厚气泡膜每卷 10 米长、50 厘米宽，气泡直径 1 厘米、加厚 30%。\n\n用于包裹易碎品（玻璃杯、化妆品、电子产品等），缓冲抗震效果比普通气泡膜更强，反复缠绕不易破。剪裁自由，家庭搬家、网店发货、寄快递都能用，是防震包装的必备材料。"},
    {"name": "物流行业模型摆件", "emoji": "🚚", "desc": "经典干线卡车 1:64", "price": 68.0, "color": "#fce7f3", "image": "/static/products/p3.jpg",
     "detail": "1:64 比例经典干线牵引卡车合金模型，车头、货柜可分离，车轮带减震结构。\n\n采用锌合金压铸工艺，驾驶室细节、车灯、涂装logo均按真实干线卡车还原，配有透明展示底座。既是物流人情怀收藏，也是书桌、办公室的个性摆件，送礼自用都合适。"},
    {"name": "保温生鲜箱 25L", "emoji": "🧊", "desc": "生鲜运输锁冷 48h", "price": 39.9, "color": "#dbeafe", "image": "/static/products/p4.jpg",
     "detail": "25 升容量保温生鲜箱，采用食品级 PP 内胆 + 加厚 PU 保温层，配合冰袋可实现 48 小时锁冷。\n\n箱体密封防水，承重 20kg，适合运输水果、海鲜、肉类、乳制品等生鲜货物。盖子带扣锁设计，堆叠运输不滑落，是生鲜电商和冷链配送的理想选择。"},
    {"name": "便携电子秤 50kg", "emoji": "⚖️", "desc": "寄件称重不踩坑", "price": 25.0, "color": "#dcfce7", "image": "/static/products/p5.jpg",
     "detail": "便携电子手提秤，量程 0.01-50kg，精度 10 克，LCD 液晶夜显屏。\n\n寄件前先称一称，运费心里有数，避免超重补差价。机身仅手掌大小，自带钢钩和提带，可称行李箱、包裹、快递，出差旅行也能用来防超重。一键清零、自动关机，纽扣电池供电耐用一年。"},
    {"name": "行李寄存袋 加厚", "emoji": "👜", "desc": "搬家寄存两相宜", "price": 15.8, "color": "#fde8e8", "image": "/static/products/p6.jpg",
     "detail": "加厚编织行李寄存袋，尺寸 60×40×30cm，容量约 70 升，承重 30kg。\n\n采用 1680D 牛津布加防水涂层，双拉链 + 侧提手 + 肩带三用设计。搬家装衣物被褥、车站寄存行李、仓库收纳杂物都适用，磨破包赔，可反复使用。"},
    {"name": "全局定位追踪器", "emoji": "📍", "desc": "贵重货物实时查", "price": 89.0, "color": "#ede9fe", "image": "/static/products/p7.jpg",
     "detail": "全局 GPS+北斗双模定位追踪器，火柴盒大小，内置 800mAh 电池续航 7 天。\n\n放入包裹或贴在贵重货物上，手机 APP 实时查看位置、轨迹回放，超出设定范围自动报警。支持电子围栏、低电提醒，SIM 卡流量内置免充值，贵重物品寄递的安心之选。"},
    {"name": "纸箱打包套装 x20", "emoji": "📦", "desc": "五层加厚 各规格", "price": 29.9, "color": "#ffedd5", "image": "/static/products/p8.jpg",
     "detail": "五层瓦楞加厚纸箱 20 只装，包含大中小三种规格（各 6-8 只），另附赠胶带 1 卷。\n\n五层瓦楞纸比普通三层纸箱抗压强度高 60%，堆码不塌陷。搬家打包、网店发货、寄快递都能用，按规格分类装箱更省心，整套入手比单买划算。"},
]


def ensure_products(db: Session) -> None:
    if db.scalar(select(func.count()).select_from(Product)):
        # 老数据回填商品图片/详情（按名称匹配）
        by_name = {p["name"]: p for p in DEMO_PRODUCTS}
        for row in db.scalars(select(Product)).all():
            src = by_name.get(row.name)
            if src:
                changed = False
                if not row.image and src["image"]:
                    row.image = src["image"]; changed = True
                if not row.detail and src.get("detail"):
                    row.detail = src["detail"]; changed = True
                if changed:
                    db.add(row)
        db.commit()
        return
    for p in DEMO_PRODUCTS:
        db.add(Product(**p))
    db.commit()


def branch_coord(b: Branch) -> tuple[float, float]:
    """网点坐标：按城市基准 + 确定性偏移（演示环境无真实经纬度）"""
    base = CITY_COORDS.get(b.city, (120.15, 30.28))
    rnd = random.Random(b.id * 97 + 13)
    return (round(base[0] + rnd.uniform(-0.08, 0.08), 4),
            round(base[1] + rnd.uniform(-0.06, 0.06), 4))


def haversine(lon1, lat1, lon2, lat2) -> float:
    r = 6371
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 2)


def _own_order(db: Session, oid: int, user: User) -> Order:
    order = db.get(Order, oid)
    if not order:
        raise HTTPException(404, "运单不存在")
    if user.username not in (order.sender_phone, order.receiver_phone):
        raise HTTPException(403, "只能查看自己的运单")
    return order


def _create_order(db: Session, **kw) -> Order:
    order = Order(order_no=next_order_no(db), status="pending", **kw)
    db.add(order)
    db.flush()
    db.add(Track(order_id=order.id, status="pending", location=kw.get("sender_address", ""),
                 note="订单已创建，等待揽收"))
    db.commit()
    db.refresh(order)
    return order


def _restore_stock(db: Session, order: Order) -> None:
    """取消/删除订单时把扣减的库存退回（幂等：靠 order.status 防止重复退）。"""
    m = re.search(r"#(\d+)", order.remark or "")
    if not m:
        return
    p = db.get(Product, int(m.group(1)))
    if p:
        qty = max(1, int(getattr(order, "quantity", 1) or 1))
        p.stock = int(getattr(p, "stock", 0) or 0) + qty
        p.sales = max(0, int(getattr(p, "sales", 0) or 0) - qty)


# ---------- 商城 ----------
def _banners(p: Product) -> list[str]:
    """轮播图 URL 列表：兼容 JSON 数组与旧的换行分隔写法。"""
    raw = getattr(p, "banners", "") or ""
    if not raw:
        return []
    if raw.strip().startswith("["):
        try:
            return [u for u in json.loads(raw) if u]
        except Exception:
            return []
    return [u.strip() for u in raw.splitlines() if u.strip()]


def _product_out(p: Product) -> dict:
    return {"id": p.id, "name": p.name, "emoji": p.emoji, "desc": p.desc,
            "price": float(p.price), "color": p.color, "stock": p.stock,
            "sales": int(getattr(p, "sales", 0) or 0),
            "image": p.image, "detail": p.detail, "banners": _banners(p),
            "active": int(getattr(p, "active", 1) or 0),
            "ship_from": SHIP_FROM_NAME, "ship_from_address": SHIP_FROM_ADDRESS}


@router.get("/products")
def products(keyword: str = "", min_price: float | None = None, max_price: float | None = None,
             sort: str = "default", db: Session = Depends(get_db)):
    """APP 只读：上架商品 + 关键词搜索 + 价格区间筛选 + 排序。"""
    ensure_products(db)
    stmt = select(Product).where(getattr(Product, "active", 1) == 1)
    if keyword and keyword.strip():
        like = f"%{keyword.strip()}%"
        stmt = stmt.where(or_(Product.name.like(like), Product.desc.like(like)))
    if min_price is not None:
        stmt = stmt.where(Product.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    order_map = {
        "price_asc": Product.price.asc(),
        "price_desc": Product.price.desc(),
        "sales": getattr(Product, "sales", Product.id).desc(),
        "newest": Product.id.desc(),
    }
    stmt = stmt.order_by(order_map.get(sort, Product.id.asc()))
    return [_product_out(p) for p in db.scalars(stmt).all()]


# ---------- 后台商品管理（后台操作员/管理员均可写，APP 无写入口） ----------
@router.get("/admin/products")
def admin_products(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """后台商品列表：登录用户可读写；下架后 APP 列表立即不再展示。"""
    ensure_products(db)
    return [_product_out(p) for p in db.scalars(select(Product).order_by(Product.id.desc())).all()]


@router.post("/admin/products/upload")
async def admin_product_upload(file: UploadFile = File(...), _: User = Depends(current_user)):
    """后台上传商品主图 / 轮播图，返回 /static/uploads/admin/xxx 的可访问 URL。"""
    ext = Path(file.filename or "").suffix.lower()
    if ext not in IMAGE_EXTS:
        raise HTTPException(400, f"图片类型不支持：{ext or '无扩展名'}")
    data = await file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(400, "图片不能超过 10MB")
    name = f"{uuid.uuid4().hex}{ext}"
    (ADMIN_UPLOAD_DIR / name).write_bytes(data)
    return {"ok": True, "url": f"/static/uploads/admin/{name}"}


@router.post("/admin/products")
def admin_product_create(payload: dict, _: User = Depends(current_user), db: Session = Depends(get_db)):
    """后台新增商品，APP 列表会立即读取到。"""
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(400, "商品名称必填")
    banners = payload.get("banners") or []
    if isinstance(banners, str):
        banners = [u.strip() for u in banners.splitlines() if u.strip()]
    if not isinstance(banners, list):
        banners = []
    p = Product(
        name=name[:80],
        emoji=str(payload.get("emoji") or "📦")[:10],
        desc=str(payload.get("desc") or "")[:200],
        price=float(payload.get("price") or 0),
        color=str(payload.get("color") or "#e0f2fe")[:20],
        stock=int(payload.get("stock") or 999),
        image=str(payload.get("image") or "")[:300],
        detail=str(payload.get("detail") or ""),
        banners=json.dumps([str(u) for u in banners if u], ensure_ascii=False),
        active=int(payload.get("active", 1)),
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return _product_out(p)


@router.put("/admin/products/{pid}")
def admin_product_update(pid: int, payload: dict, _: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(404, "商品不存在")
    for key in ("name", "emoji", "desc", "price", "color", "stock", "image", "detail", "active"):
        if key in payload:
            setattr(p, key, payload[key])
    if "banners" in payload:
        b = payload["banners"]
        if isinstance(b, str):
            b = [u.strip() for u in b.splitlines() if u.strip()]
        p.banners = json.dumps([str(u) for u in (b or []) if u], ensure_ascii=False)
    db.add(p)
    db.commit()
    db.refresh(p)
    return _product_out(p)


@router.delete("/admin/products/{pid}")
def admin_product_delete(pid: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    """下架商品（保留数据，APP 不再展示）。"""
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(404, "商品不存在")
    p.active = 0
    db.commit()
    return {"ok": True, "message": "已下架"}


@router.post("/buy/{pid}")
def buy(pid: int, payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    receiver_name = str(payload.get("receiver_name", "")).strip()
    receiver_phone = str(payload.get("receiver_phone", "")).strip()
    addr = str(payload.get("address", "")).strip()
    if not receiver_name:
        raise HTTPException(400, "请填写收货人姓名")
    if not re.fullmatch(r"1[3-9]\d{9}", receiver_phone):
        raise HTTPException(400, "请填写正确的11位手机号")
    if not addr:
        raise HTTPException(400, "请填写收货地址")
    ensure_products(db)
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(404, "商品不存在")
    # 数量与规格
    try:
        qty = int(payload.get("quantity") or 1)
    except (TypeError, ValueError):
        qty = 1
    qty = max(1, min(qty, 99))
    spec = str(payload.get("spec", "") or "").strip()[:60]
    # 库存校验：缺货拒绝下单
    stock = int(getattr(p, "stock", 999) or 0)
    if stock < qty:
        raise HTTPException(409, f"库存不足，当前仅剩 {stock} 件")
    first = db.scalar(select(Branch).order_by(Branch.id))
    # 前端用高德 Geocoder 解析收货地址得到真实坐标（GCJ-02），解析失败时留空由地图回退
    def coord(key):
        try:
            v = float(payload.get(key))
            return v if -180 <= v <= 180 else None
        except (TypeError, ValueError):
            return None
    # 优惠券：校验归属与可用性，抵扣额下单即锁定
    from routers.features import coupon_for_order
    coupon = coupon_for_order(db, payload.get("coupon_id"), user.id)
    discount = float(coupon.amount) if coupon else 0.0
    order = _create_order(
        db,
        sender_name="智慧商城仓库",
        sender_phone="10086",
        sender_address=SHIP_FROM_NAME + " · " + SHIP_FROM_ADDRESS,
        receiver_name=receiver_name,
        receiver_phone=receiver_phone,
        receiver_address=addr,
        origin_branch_id=first.id if first else None,
        origin_lng=coord("origin_lng"), origin_lat=coord("origin_lat"),
        dest_lng=coord("dest_lng"), dest_lat=coord("dest_lat"),
        goods=f"{p.name} ×{qty}" + (f"（{spec}）" if spec else ""),
        quantity=qty,
        spec=spec,
        weight_kg=round(random.uniform(0.5, 3.0), 2),
        remark=f"商城下单 #{p.id}",
    )
    p.stock = stock - qty   # 下单扣减库存
    p.sales = int(getattr(p, "sales", 0) or 0) + qty  # 累加销量
    if coupon:
        order.coupon_id = coupon.id            # 占用券
        order.coupon_discount = discount
        coupon.order_id = order.id
        db.commit()                            # _create_order 内已 commit，这里需再次提交券占用
        db.refresh(order)
    payable = round(max(0.01, float(p.price) * qty - discount), 2)
    return {"ok": True, "order_id": order.id, "order_no": order.order_no,
            "amount": payable, "discount": discount, "quantity": qty,
            "message": "下单成功，请完成支付，审核通过后即派发货物"}


# ---------- 我的快递 ----------
@router.get("/my-orders")
def my_orders(user: User = Depends(current_user), db: Session = Depends(get_db)):
    phones = {user.username, user.bound_phone} - {""}
    rows = db.scalars(
        select(Order)
        .where(or_(*[or_(Order.sender_phone == p, Order.receiver_phone == p) for p in phones]))
        .order_by(Order.created_at.desc()).limit(50)
    ).all()
    out = []
    ids = [o.id for o in rows]
    paid_ids = set(db.scalars(select(Payment.order_id).where(
        Payment.order_id.in_(ids), Payment.status.in_(["paid", "approved"]))).all()) if ids else set()
    # created_at 由数据库 func.now() 写入的是 UTC，比较必须用 UTC，否则差 8 小时导致刚下单就被判超时
    now = datetime.utcnow()
    expired = []
    for o in rows:
        role = "收件" if o.receiver_phone in phones else "寄件"
        pid_m = re.search(r"#(\d+)", o.remark or "")
        prod = db.get(Product, int(pid_m.group(1))) if pid_m else None
        payable = bool(prod)
        # 商城单超过 10 分钟未支付 → 自动取消
        expire_in = None
        if payable and o.status == "pending" and o.id not in paid_ids:
            remain = PAY_TIMEOUT_SEC - int((now - o.created_at).total_seconds())
            if remain <= 0:
                o.status = "cancelled"
                db.add(Track(order_id=o.id, status="cancelled",
                             location=o.sender_address or "",
                             note="超时未支付，订单自动取消"))
                from routers.features import release_coupon
                release_coupon(db, o.id)   # 超时释放未核销的券
                _restore_stock(db, o)      # 超时退回库存
                expired.append(o)
            else:
                expire_in = remain
        out.append({
            "id": o.id, "order_no": o.order_no, "goods": o.goods,
            "status": o.status, "status_label": STATUS_LABEL.get(o.status, o.status),
            "sender_address": o.sender_address, "receiver_address": o.receiver_address,
            "weight_kg": float(o.weight_kg), "role": role,
            "payable": payable, "paid": o.id in paid_ids,
            "product_id": prod.id if prod else None,
            "driver_id": o.driver_id,
            "amount": round(max(0.01, float(prod.price) * max(1, int(getattr(o, "quantity", 1) or 1)) - float(getattr(o, "coupon_discount", 0) or 0)), 2) if prod else 0.0,
            "quantity": max(1, int(getattr(o, "quantity", 1) or 1)),
            "spec": getattr(o, "spec", "") or "",
            "coupon_discount": float(getattr(o, "coupon_discount", 0) or 0),
            "settlement_status": getattr(o, "settlement_status", "unsettled") or "unsettled",
            "expire_in": expire_in,
            "contact_phone": CONTACT_PHONE,
            "created_at": (o.created_at + timedelta(hours=8)).strftime("%m-%d %H:%M"),
        })
    if expired:
        db.commit()
    return out


@router.get("/my-orders/{oid}", response_model=OrderDetail)
def my_order_detail(oid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    order = _own_order(db, oid, user)
    data = OrderDetail.model_validate(order)
    data.contact_phone = CONTACT_PHONE
    return data


@router.get("/my-orders/{oid}/tracks", response_model=list[TrackOut])
def my_order_tracks(oid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    order = _own_order(db, oid, user)
    return order.tracks


@router.get("/my-orders/{oid}/map")
def my_order_map(oid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """我的快递地图数据：起终点按用户填写地址真实解析的经纬度，按状态与时间推进运输进度。"""
    order = _own_order(db, oid, user)

    def point(lng, lat, name, address):
        if lng is not None and lat is not None:
            return {"name": name, "address": address, "lng": float(lng), "lat": float(lat), "real": True}
        # 历史订单没有解析坐标：按地址文本回退到城市中心（仅兼容旧数据）
        text = address or ""
        city = next((c for c in CITY_COORDS if c in text), None)
        if not city:
            city = "杭州"
        lon, lat = CITY_COORDS[city]
        return {"name": name, "address": address, "lng": lon, "lat": lat, "real": False}

    origin = point(order.origin_lng, order.origin_lat,
                   order.sender_name or "发货地", order.sender_address)
    dest = point(order.dest_lng, order.dest_lat,
                 order.receiver_name or "收货地", order.receiver_address)

    # 进度：按状态 + 下单经过时间估算，避免所有运单固定停在同一比例
    progress = {"pending": 0, "picked": 0.1, "delivered": 1,
                "exception": 0.6, "cancelled": 0}.get(order.status)
    if progress is None:  # transit
        hours = max(0.0, (datetime.utcnow() - order.created_at).total_seconds() / 3600)
        progress = min(0.92, 0.2 + hours * 0.03)

    driver = None
    if order.driver_id:
        d = db.get(Driver, order.driver_id)
        if d:
            driver = {"name": d.name, "phone": d.phone}
    vehicle = None
    if order.vehicle_id:
        v = db.get(Vehicle, order.vehicle_id)
        if v:
            vehicle = {"plate": v.plate, "model": v.model}

    real = origin.get("real") and dest.get("real")
    return {
        "order_no": order.order_no,
        "status": order.status,
        "status_label": STATUS_LABEL.get(order.status, order.status),
        "goods": order.goods,
        "origin": origin, "dest": dest,
        "progress": round(progress, 3),
        "driver": driver, "vehicle": vehicle,
        "tracks": [{"status": t.status, "location": t.location, "note": t.note,
                    "created_at": (t.created_at + timedelta(hours=8)).strftime("%m-%d %H:%M")}
                   for t in order.tracks],  # created_at 存 UTC，显示 +8
        "demo_coords": not real,
        "tip": ("起终点按填写地址解析，车辆位置按运输进度估算；道路拥堵来自高德实时交通"
                if real else "历史运单缺少地址坐标，按城市估算；道路拥堵来自高德实时交通"),
    }


@router.delete("/my-orders/{oid}")
def delete_my_order(oid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """删除自己的待支付/已取消订单；已付款或已发货订单不允许删除。"""
    order = _own_order(db, oid, user)
    if order.status not in ("pending", "cancelled"):
        raise HTTPException(409, "已发货订单不可删除")
    active_pay = db.scalar(select(Payment).where(
        Payment.order_id == oid, Payment.status.in_(["paid", "approved"])))
    if active_pay:
        raise HTTPException(409, "订单已付款，请联系管理员处理")
    if order.status == "pending":
        _restore_stock(db, order)  # 待支付删除退回库存
    db.delete(order)
    db.commit()
    return {"ok": True, "message": "订单已删除"}


# ---------- 寄快递 ----------
@router.post("/send")
def send_parcel(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    name = str(payload.get("receiver_name", "")).strip()
    phone = str(payload.get("receiver_phone", "")).strip()
    addr = str(payload.get("receiver_address", "")).strip()
    goods = str(payload.get("goods", "个人寄件")).strip() or "个人寄件"
    weight = float(payload.get("weight_kg") or 1.0)
    if not name or not phone:
        raise HTTPException(400, "请填写收件人姓名和电话")
    first = db.scalar(select(Branch).order_by(Branch.id))

    def coord(key):
        try:
            v = float(payload.get(key))
            return v if -180 <= v <= 180 else None
        except (TypeError, ValueError):
            return None
    sender_addr = str(payload.get("sender_address", "")).strip() or "本人寄件（网点自送）"
    urgency = str(payload.get("urgency") or "normal")[:10]
    if urgency not in ("normal", "urgent", "critical"):
        urgency = "normal"
    pickup_type = str(payload.get("pickup_type") or "station")[:20]
    if pickup_type not in ("door", "station"):
        pickup_type = "station"
    order = _create_order(
        db,
        sender_name=user.username,
        sender_phone=user.username,
        sender_address=sender_addr,
        receiver_name=name,
        receiver_phone=phone,
        receiver_address=addr,
        origin_branch_id=first.id if first else None,
        origin_lng=coord("origin_lng"), origin_lat=coord("origin_lat"),
        dest_lng=coord("dest_lng"), dest_lat=coord("dest_lat"),
        goods=goods,
        weight_kg=weight,
        service_type=str(payload.get("service_type") or "express")[:30],
        urgency=urgency,
        pickup_type=pickup_type,
        remark="用户端寄件 · " + SERVICES.get(str(payload.get("service_type") or "express"), "寄快递"),
    )
    # 智能派单：算距离 → 定承运商 → 上门取件立即就近派司机
    from routers.payments import assign_nearest_driver, decide_carrier, order_distance_km
    dist = order_distance_km(order)
    carrier, reason = decide_carrier(urgency, weight, dist)
    order.carrier = carrier
    note = reason
    if pickup_type == "door":
        note += "；上门取件"
        note += "；" + assign_nearest_driver(db, order)
        order.status = "picked"
        db.add(Track(order_id=order.id, status="picked",
                     location=sender_addr,
                     note=f"{carrier}已接单，{note}；司机正在上门揽收"))
    else:
        note += "；等待网点揽收"
    order.dispatch_note = note[:200]
    db.commit()
    msg = (f"下单成功：{carrier}承运，{note}" if pickup_type == "door"
           else f"寄件下单成功：{carrier}承运，等待网点揽收")
    return {"ok": True, "order_id": order.id, "order_no": order.order_no,
            "carrier": carrier, "dispatch_note": order.dispatch_note,
            "message": msg}


@router.get("/send-qrcode")
def send_qrcode(receiver_name: str = "", receiver_phone: str = "", receiver_address: str = "",
                goods: str = "个人寄件", weight_kg: float = 1.0, request: Request = None):
    """生成寄件码：内容为 APP「扫码寄件」可识别的链接，扫码后自动带出收件信息。"""
    payload = {
        "receiver_name": receiver_name[:40], "receiver_phone": receiver_phone[:20],
        "receiver_address": receiver_address[:120], "goods": (goods or "个人寄件")[:60],
        "weight_kg": weight_kg,
    }
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    data = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    base = (os.getenv("PUBLIC_BASE_URL") or (str(request.base_url) if request else None)
            or "https://120.55.102.191").rstrip("/")
    url = f"{base}/app/#/scan-send?d={data}"
    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png",
                    headers={"Cache-Control": "no-store"})


# ---------- 附近网点 ----------
@router.get("/nearby")
def nearby(lat: float = 30.28, lon: float = 120.15, db: Session = Depends(get_db)):
    rows = db.scalars(select(Branch).order_by(Branch.id)).all()
    items = []
    for b in rows:
        blo, bla = branch_coord(b)
        items.append({
            "id": b.id, "code": b.code, "name": b.name, "city": b.city,
            "address": b.address, "phone": b.phone,
            "lon": blo, "lat": bla,
            "distance_km": haversine(lon, lat, blo, bla),
        })
    items.sort(key=lambda x: x["distance_km"])
    return items[:10]


# ---------- 支付（扫码收款 + 后台审核） ----------
def _mall_amount(db: Session, order: Order) -> float:
    """商城单应付 = 商品价格（remark #pid）- 下单锁定的优惠券抵扣；寄件单不在线支付。"""
    m = re.search(r"#(\d+)", order.remark or "")
    if not m:
        return 0.0
    p = db.get(Product, int(m.group(1)))
    if not p:
        return 0.0
    discount = float(getattr(order, "coupon_discount", 0) or 0)
    qty = max(1, int(getattr(order, "quantity", 1) or 1))
    return round(max(0.01, float(p.price) * qty - discount), 2)


def _ensure_not_paid(db: Session, oid: int):
    dup = db.scalar(select(Payment).where(
        Payment.order_id == oid, Payment.status.in_(["paid", "approved"])))
    if dup:
        raise HTTPException(409, "该订单已提交过付款，请等待审核或查看支付记录")


@router.post("/pay/{oid}")
def pay(oid: int, payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """选择支付方式：仅返回收款码与金额，不生成支付记录（用户确认付款后才生成）。"""
    order = _own_order(db, oid, user)
    method = payload.get("method", "wechat")
    if method not in ("wechat", "alipay"):
        raise HTTPException(400, "支付方式仅支持 wechat / alipay")
    amount = _mall_amount(db, order)
    if amount <= 0:
        raise HTTPException(400, "该运单无需在线支付")
    _ensure_not_paid(db, oid)
    return {"ok": True, "amount": amount,
            "qr": "/static/pay/wechat_qr.jpg" if method == "wechat" else "/static/pay/alipay_qr.jpg",
            "message": "请扫码支付后点击「我已完成支付」"}


@router.post("/pay-confirm/{oid}")
def pay_confirm(oid: int, payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """用户声明已付款：静态收款码无到账凭证，生成记录后由系统/人工核验。"""
    order = _own_order(db, oid, user)
    method = payload.get("method", "wechat")
    if method not in ("wechat", "alipay"):
        raise HTTPException(400, "支付方式仅支持 wechat / alipay")
    amount = _mall_amount(db, order)
    if amount <= 0:
        raise HTTPException(400, "该运单无需在线支付")
    _ensure_not_paid(db, oid)
    rec = Payment(order_id=oid, user_id=user.id, method=method, amount=amount)
    db.add(rec)
    from routers.features import mark_coupon_used
    mark_coupon_used(db, oid)   # 支付确认即核销优惠券
    db.commit()
    db.refresh(rec)
    return {"ok": True, "payment_id": rec.id,
            "message": "支付记录已提交，系统核验到账后自动派发，异常订单由人工核实"}


# ---------- 支付宝沙箱支付（完整闭环：跳收银台 → 异步回调记账 → 回跳查询结果） ----------
def _record_ali_paid(db: Session, order_no: str, params: dict):
    """根据支付宝通知幂等生成支付记录（待审核），不推进订单状态。"""
    # 积分购买订单（PTS 前缀）：验签后直接到账，不生成商城支付记录
    if order_no.startswith("PTS"):
        from routers.features import record_point_paid
        if record_point_paid(db, order_no, params):
            print(f"[alipay] 积分订单{order_no}已到账")
        return
    # 余额充值（RCH）/ 券包抢购（RCP）：验签后幂等到账
    if order_no.startswith("RCH"):
        from routers.benefits import record_recharge_paid
        if record_recharge_paid(db, order_no):
            print(f"[alipay] 充值订单{order_no}已到账")
        return
    if order_no.startswith("RCP"):
        from routers.benefits import record_coupon_pack_paid
        if record_coupon_pack_paid(db, order_no):
            print(f"[alipay] 券包订单{order_no}已到账")
        return
    order = db.scalar(select(Order).where(Order.order_no == order_no))
    if not order:
        print(f"[alipay] 通知的订单号不存在: {order_no}")
        return
    dup = db.scalar(select(Payment).where(
        Payment.order_id == order.id, Payment.status.in_(["paid", "approved"])))
    if dup:
        print(f"[alipay] 订单{order_no}已有支付记录，跳过（幂等）")
        return
    owner = db.scalar(select(User).where(or_(
        User.username == order.receiver_phone,
        User.bound_phone == order.receiver_phone)))
    if not owner:
        print(f"[alipay] 订单{order_no}找不到归属用户，跳过")
        return
    amount = params.get("total_amount")
    rec = Payment(order_id=order.id, user_id=owner.id, method="alipay",
                  amount=float(amount) if amount else _mall_amount(db, order), verified=1)
    db.add(rec)
    from routers.features import mark_coupon_used
    mark_coupon_used(db, order.id)   # 支付宝到账核销优惠券
    db.commit()
    print(f"[alipay] 订单{order_no}支付成功，已生成支付记录 id={rec.id} amount={rec.amount}")
    # 到账已验签：自动核验通过就直接派发，异常记录留下原因等人工处理
    from routers.payments import auto_review_one
    changed, note = auto_review_one(db, rec)
    print(f"[alipay] 自动审核 id={rec.id} {'通过' if changed else '转人工'}：{note}")


@router.get("/alipay/pay/{oid}")
def alipay_pay(oid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """构造支付宝沙箱收银台跳转 URL。

    按设备分流：手机走 wap.pay（手机收银台），电脑走 page.pay（扫码页）。
    沙箱二维码服务偶尔报「二维码太忙」，此时可点收银台上的「继续浏览器付款」
    用账号支付；服务恢复后电脑端正常显示可扫二维码。未配置时回落收款码。
    """
    order = _own_order(db, oid, user)
    amount = _mall_amount(db, order)
    if amount <= 0:
        raise HTTPException(400, "该运单无需在线支付")
    _ensure_not_paid(db, oid)
    if not ali.configured():
        return {"ok": False, "configured": False}
    ua = request.headers.get("user-agent", "").lower()
    wap = any(k in ua for k in ("mobile", "android", "iphone", "ipad", "micromessenger"))
    url = ali.build_pay_url(
        order.order_no, amount,
        subject=(order.goods or "商城订单")[:60],
        timestamp=bj_now().strftime("%Y-%m-%d %H:%M:%S"),
        wap=wap,
    )
    return {"ok": True, "configured": True, "url": url, "order_no": order.order_no, "wap": wap}


@router.get("/alipay/qr/{oid}")
def alipay_qr(oid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """当面付二维码：后端预下单 + 本地生成二维码图片，绕开沙箱收银台二维码故障。"""
    order = _own_order(db, oid, user)
    amount = _mall_amount(db, order)
    if amount <= 0:
        raise HTTPException(400, "该运单无需在线支付")
    _ensure_not_paid(db, oid)
    if not ali.configured():
        raise HTTPException(400, "沙箱未配置")
    import io
    import base64 as b64
    import qrcode
    try:
        qr_text = ali.precreate_qr(order.order_no, amount, (order.goods or "商城订单")[:60])
        img = qrcode.make(qr_text)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        data_url = "data:image/png;base64," + b64.b64encode(buf.getvalue()).decode()
        return {"ok": True, "qr": data_url, "qr_text": qr_text,
                "order_no": order.order_no, "amount": amount}
    except Exception as e:
        raise HTTPException(502, f"生成支付宝二维码失败: {e}")


@router.post("/alipay/notify")
async def alipay_notify(request: Request, db: Session = Depends(get_db)):
    """支付宝服务器异步回调（免登录）：验签通过后幂等生成支付记录。"""
    body = (await request.body()).decode("utf-8", "replace")
    params = dict(parse_qsl(body, keep_blank_values=True))
    ok = bool(params) and ali.verify(params)
    print(f"[alipay] notify out_trade_no={params.get('out_trade_no')} "
          f"trade_status={params.get('trade_status')} verify={ok}")
    if not ok:
        return "fail"
    if params.get("trade_status") in ("TRADE_SUCCESS", "TRADE_FINISHED"):
        _record_ali_paid(db, params.get("out_trade_no", ""), params)
    return "success"


@router.get("/alipay/return")
def alipay_return(request: Request, db: Session = Depends(get_db)):
    """支付完成浏览器同步回跳：带结果参数跳回 APP 商城页，前端据此查询并提示。"""
    params = dict(request.query_params)
    status = "none"
    if ali.configured() and params.get("sign") and ali.verify(params):
        if params.get("trade_status") in ("TRADE_SUCCESS", "TRADE_FINISHED"):
            _record_ali_paid(db, params.get("out_trade_no", ""), params)
            status = "success"
    out_no = params.get("out_trade_no", "")
    if out_no.startswith("PTS"):
        # 积分购买：回跳积分页，前端据此查到账状态
        return RedirectResponse(f"/app/#/points?ali_return={status}&no={out_no}")
    if out_no.startswith("RCH"):
        return RedirectResponse(f"/app/#/member?ali_return={status}&no={out_no}")
    if out_no.startswith("RCP"):
        return RedirectResponse(f"/app/#/benefits?ali_return={status}&no={out_no}")
    order = db.scalar(select(Order).where(Order.order_no == out_no))
    if order:
        return RedirectResponse(f"/app/#/mall?ali_return={status}&oid={order.id}")
    return RedirectResponse("/app/#/mall")


@router.get("/alipay/status/{oid}")
def alipay_status(oid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """回跳后前端轮询：该订单是否已生成支付记录（异步回调可能有数秒延迟）。"""
    _own_order(db, oid, user)
    rec = db.scalar(select(Payment).where(Payment.order_id == oid).order_by(Payment.id.desc()))
    return {"paid": bool(rec and rec.status in ("paid", "approved")),
            "status": rec.status if rec else None}


@router.get("/my-payments")
def my_payments(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Payment).where(Payment.user_id == user.id)
                      .order_by(Payment.created_at.desc()).limit(30)).all()
    out = []
    for r in rows:
        o = db.get(Order, r.order_id)
        out.append({
            "id": r.id, "order_no": o.order_no if o else "", "goods": o.goods if o else "",
            "method": r.method, "amount": float(r.amount), "status": r.status,
            "created_at": (r.created_at + timedelta(hours=8)).strftime("%m-%d %H:%M"),
        })
    return out


# ---------- 用户取消订单 ----------
@router.post("/cancel/{oid}")
def cancel_order(oid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """用户主动取消订单：状态与后台同步，待审核的支付记录一并驳回。"""
    order = _own_order(db, oid, user)
    if order.status not in ("pending",):
        raise HTTPException(409, "当前状态不可取消（货物已揽收/配送中，请联系客服）")
    order.status = "cancelled"
    db.add(Track(order_id=order.id, status="cancelled",
                 location=order.sender_address or "",
                 note="用户主动取消订单"))
    # 同步后台：待审核的支付记录自动驳回
    pay_rec = db.scalar(select(Payment).where(
        Payment.order_id == order.id, Payment.status == "paid"))
    if pay_rec:
        pay_rec.status = "rejected"
        pay_rec.reviewed_at = bj_now()
    from routers.features import release_coupon
    release_coupon(db, order.id)   # 取消订单释放未核销的券
    _restore_stock(db, order)      # 取消退回库存
    db.commit()
    return {"ok": True, "message": "订单已取消"}


# ---------- IP 定位兜底（HTTP 页面浏览器禁用精确定位时的服务端兜底） ----------
@router.get("/ip-locate")
def ip_locate(request: Request):
    """按客户端公网 IP 免费库定位到城市级坐标，不依赖浏览器定位权限与 HTTPS。"""
    ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if not ip:
        ip = request.client.host if request.client else ""
    if not ip or ip.startswith(("10.", "192.168.", "172.16.", "172.17.", "172.18.", "172.19.",
                                "172.2", "172.30.", "172.31.", "127.")):
        return {"ok": False}
    import json as _json
    from urllib.request import urlopen
    for url in (
        f"http://ip-api.com/json/{ip}?lang=zh-CN&fields=status,city,lat,lon",
        f"https://whois.pconline.com.cn/ipJson.jsp?ip={ip}&json=true",
    ):
        try:
            with urlopen(url, timeout=4) as r:
                d = _json.loads(r.read().decode("gbk" if "pconline" in url else "utf-8", "ignore"))
            if d.get("status") == "success" and d.get("lat"):
                return {"ok": True, "city": d.get("city", ""), "lat": d["lat"], "lon": d["lon"]}
        except Exception:
            continue
    return {"ok": False}


# ---------- 常用信息：寄件/取件 首次填写、后续一键填充 ----------
def _load_common(raw: str):
    if not raw:
        return None
    try:
        d = json.loads(raw)
        return d if isinstance(d, dict) and d else None
    except (ValueError, TypeError):
        return None


@router.get("/common-info")
def get_common_info(user: User = Depends(current_user)):
    """读取当前用户的常用寄件/取件信息（首次为空，前端据此提示填写）。"""
    return {
        "send": _load_common(getattr(user, "common_send", "")),
        "pickup": _load_common(getattr(user, "common_pickup", "")),
    }


@router.post("/common-info")
def save_common_info(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """保存常用信息：kind=send|pickup，data 为要记住的字段字典。"""
    kind = str(payload.get("kind", ""))
    data = payload.get("data")
    if kind not in ("send", "pickup") or not isinstance(data, dict):
        raise HTTPException(400, "kind 需为 send 或 pickup，data 需为对象")
    # 只保留非空字段，避免把空值覆盖进常用信息
    clean = {k: v for k, v in data.items() if v not in (None, "")}
    raw = json.dumps(clean, ensure_ascii=False)
    if len(raw) > 8000:
        raise HTTPException(413, "常用信息过大")
    if kind == "send":
        user.common_send = raw
    else:
        user.common_pickup = raw
    db.commit()
    return {"ok": True, "kind": kind, "data": clean}


# ---------- 个人资料：头像 / 昵称 / 绑定 ----------
def _mask_phone(p: str) -> str:
    return f"{p[:3]}****{p[7:]}" if len(p) == 11 else p


@router.get("/profile")
def profile(user: User = Depends(current_user)):
    return {
        "id": user.id,
        "username": user.username, "role": user.role,
        "display_name": user.display_name or user.username,
        "avatar": user.avatar or "",
        "bound_phone": _mask_phone(user.bound_phone) if user.bound_phone else "",
        "bound_wechat": user.bound_wechat or "",
        "bound_qq": user.bound_qq or "",
        "created_at": (user.created_at + timedelta(hours=8)).strftime("%Y-%m-%d"),
    }


@router.post("/profile")
def update_profile(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    name = str(payload.get("display_name", "")).strip()
    avatar = str(payload.get("avatar", "")).strip()
    if name:
        user.display_name = name[:20]
    if avatar:
        if len(avatar) > 400_000:
            raise HTTPException(413, "头像图片过大，请换小图")
        if not avatar.startswith("data:image/"):
            raise HTTPException(400, "头像格式不正确")
        user.avatar = avatar
    db.commit()
    return {"ok": True, "message": "资料已更新"}


@router.post("/bind/phone")
def bind_phone(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """绑定手机号：需先获取短信验证码（真实短信/演示回显由系统配置决定）。"""
    from routers.auth import _sms_codes
    phone = str(payload.get("phone", "")).strip()
    code = str(payload.get("code", "")).strip()
    if not re.fullmatch(r"1\d{10}", phone):
        raise HTTPException(400, "请输入正确的 11 位手机号")
    item = _sms_codes.get(phone)
    if not item or item[0] != code or item[1] < time.time():
        raise HTTPException(401, "验证码错误或已过期")
    _sms_codes.pop(phone, None)
    clash = db.scalar(select(User).where(User.username == phone))
    if clash and clash.id != user.id:
        raise HTTPException(409, "该手机号已被其他账号绑定")
    user.bound_phone = phone
    db.commit()
    return {"ok": True, "message": f"手机号 {_mask_phone(phone)} 绑定成功"}


@router.post("/bind/social")
def bind_social(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """绑定微信/QQ。演示模式由前端确认；接开放平台后此处换成 OAuth 回调落库。"""
    kind = payload.get("kind", "")
    nick = str(payload.get("nickname", "")).strip()[:30]
    if kind not in ("wechat", "qq") or not nick:
        raise HTTPException(400, "参数不完整")
    if kind == "wechat":
        user.bound_wechat = nick
    else:
        user.bound_qq = nick
    db.commit()
    return {"ok": True, "message": f"{'微信' if kind == 'wechat' else 'QQ'}「{nick}」绑定成功"}


# ---------- 上门取件：司机实时位置 ----------
@router.post("/driver/location")
def report_driver_location(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """司机端定时上报经纬度，供就近派单使用。演示系统登录用户均可上报。"""
    driver_id = payload.get("driver_id")
    try:
        lng, lat = float(payload.get("lng")), float(payload.get("lat"))
    except (TypeError, ValueError):
        raise HTTPException(400, "经纬度格式不正确")
    if not (-180 <= lng <= 180 and -90 <= lat <= 90):
        raise HTTPException(400, "经纬度超出范围")
    driver = db.get(Driver, driver_id) if driver_id else None
    if not driver:
        raise HTTPException(404, "司机不存在")
    driver.lng, driver.lat, driver.last_location_at = lng, lat, bj_now()
    db.commit()
    return {"ok": True, "driver_id": driver.id, "name": driver.name,
            "lng": lng, "lat": lat, "reported_at": driver.last_location_at.strftime("%Y-%m-%d %H:%M:%S")
            if driver.last_location_at else ""}


@router.get("/drivers/locations")
def drivers_locations(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """查看所有司机当前位置（演示：地图展示与就近派单验证）。"""
    rows = db.scalars(select(Driver).order_by(Driver.id)).all()
    return [{"id": d.id, "name": d.name, "status": d.status,
             "lng": float(d.lng) if d.lng is not None else None,
             "lat": float(d.lat) if d.lat is not None else None,
             "last_location_at": d.last_location_at.strftime("%Y-%m-%d %H:%M:%S") if d.last_location_at else ""}
            for d in rows]


@router.get("/dispatch/rules")
def dispatch_rules(_: User = Depends(current_user)):
    """对外说明智能派单规则，前端可展示。"""
    return {
        "urgency": {"normal": "普通", "urgent": "加急", "critical": "特急"},
        "rules": [
            "急件（加急/特急）+ 同城 80km 内 + 20kg 以下 → 顺丰，保时效",
            "普通件 / 跨城 / 大件 → 邮政，覆盖广、成本低",
            "承运商确定后，在空闲司机中按实时位置距发货地由近到远派单",
            "司机未上报实时位置时，按所属网点城市坐标就近派单",
        ],
        "carriers": ["顺丰", "邮政"],
    }
