import json
from datetime import datetime, timedelta
from functools import lru_cache
from urllib.parse import quote
from urllib.request import urlopen

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import AMAP_KEY, AMAP_SECURITY_JSCODE
from db import bj_now, get_db
from models import Order, User, Vehicle
from security import current_user

router = APIRouter(prefix="/map", tags=["地图"])

# 城市中心点（GCJ-02 高德坐标系）：lng, lat
CITY_COORDS = {
    "杭州": (120.155070, 30.274085),
    "上海": (121.473701, 31.230416),
    "南京": (118.796877, 32.060255),
    "北京": (116.397428, 39.909230),
    "广州": (113.280637, 23.125178),
    "深圳": (114.057868, 22.543099),
    "成都": (104.065735, 30.659462),
    "重庆": (106.504962, 29.533155),
    "武汉": (114.298572, 30.584355),
    "西安": (108.948024, 34.263161),
    "郑州": (113.665412, 34.757975),
    "石家庄": (114.514859, 38.042306),
    "济南": (117.120512, 36.651824),
    "青岛": (120.369557, 36.094406),
    "苏州": (120.585316, 31.298886),
    "天津": (117.190182, 39.125596),
    "合肥": (117.285696, 31.863531),
    "长沙": (112.982277, 28.194085),
    "南昌": (115.892151, 28.676493),
    "福州": (119.296494, 26.074507),
    "厦门": (118.089425, 24.479833),
    "沈阳": (123.431475, 41.805698),
    "长春": (125.324500, 43.886840),
    "昆明": (102.712251, 25.040609),
    "安阳": (114.390549, 36.099764),
    "新乡": (113.926753, 35.303494),
    "洛阳": (112.453844, 34.619656),
    "开封": (114.307394, 34.786654),
    "嘉兴": (120.755641, 30.746067),
    "宁波": (121.549857, 29.868249),
}

STATUS_PROGRESS = {"pending": 0.0, "picked": 0.12, "exception": 0.65, "delivered": 1.0}

# 城市间公路里程（km，高速常见路径），缺省按坐标直线距离×1.3 估算
CITY_DISTANCE_KM = {
    ("上海", "杭州"): 175,
    ("上海", "南京"): 300,
    ("杭州", "南京"): 280,
}
AVG_SPEED_KMH = 65


def _haversine_km(lng1, lat1, lng2, lat2):
    import math
    lng1, lat1, lng2, lat2 = map(math.radians, (lng1, lat1, lng2, lat2))
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def _eta(city_from: str, city_to: str, progress: float, points=None):
    dist = CITY_DISTANCE_KM.get(tuple(sorted((city_from, city_to))))
    if dist is None:
        if points:
            lng1, lat1, lng2, lat2 = points
        else:
            lng1, lat1 = CITY_COORDS.get(city_from, (120.155070, 30.274085))
            lng2, lat2 = CITY_COORDS.get(city_to, (120.155070, 30.274085))
        dist = max(50, int(_haversine_km(lng1, lat1, lng2, lat2) * 1.3))
    remain_km = round(dist * (1 - min(progress, 1.0)), 1)
    minutes = int(remain_km / AVG_SPEED_KMH * 60)
    eta_time = (bj_now() + timedelta(minutes=minutes)).strftime("%H:%M")
    return {"distance_km": dist, "remain_km": remain_km, "eta_minutes": minutes, "eta_time": eta_time}


@router.get("/config")
def map_config(_: User = Depends(current_user)):
    """返回前端高德 JS API 凭证（在 .env 中配置 AMAP_KEY / AMAP_SECURITY_JSCODE）。"""
    return {"key": AMAP_KEY, "security_jscode": AMAP_SECURITY_JSCODE}


@lru_cache(maxsize=512)
def _geocode(address: str):
    """高德地理编码兜底：任意中文地址 → 城市与坐标（结果缓存，失败返回 None）。"""
    if not address or not AMAP_KEY:
        return None
    try:
        url = f"https://restapi.amap.com/v3/geocode/geo?key={AMAP_KEY}&address={quote(address)}"
        with urlopen(url, timeout=3) as r:
            d = json.loads(r.read().decode("utf-8", "ignore"))
        g = (d.get("geocodes") or [None])[0]
        if not g or not g.get("location"):
            return None
        lng, lat = (float(x) for x in g["location"].split(","))
        city = (g.get("city") or g.get("province") or "").replace("市", "")
        return city or None, lng, lat
    except Exception:
        return None


def _city_of(address: str):
    if not address:
        return None
    for city in sorted(CITY_COORDS, key=len, reverse=True):
        if city in address:
            return city
    geo = _geocode(address)
    return geo[0] if geo else None


def route_of(order: Order):
    """按真实收发货地址解析起讫城市；地址无法识别时才按单号伪随机兜底。"""
    city_from = _city_of(order.sender_address or "")
    city_to = _city_of(order.receiver_address or "")
    seed = int(order.order_no[-4:]) if (order.order_no or "")[-4:].isdigit() else order.id
    if not city_from:
        city_from = list(CITY_COORDS)[(seed * 7 + 3) % len(CITY_COORDS)]
    if not city_to:
        city_to = list(CITY_COORDS)[(seed * 13 + 5) % len(CITY_COORDS)]
    return city_from, city_to


def _locate(order: Order) -> dict:
    """按城市坐标 + 运单状态/时间插值出当前位置与轨迹。"""
    city_from, city_to = route_of(order)
    lng1, lat1 = CITY_COORDS.get(city_from, (120.155070, 30.274085))
    lng2, lat2 = CITY_COORDS.get(city_to, (120.155070, 30.274085))
    # 优先使用下单时按收发货地址解析保存的真实坐标，避免定位落点与收货地址不一致
    if order.origin_lng is not None and order.origin_lat is not None:
        lng1, lat1 = float(order.origin_lng), float(order.origin_lat)
    if order.dest_lng is not None and order.dest_lat is not None:
        lng2, lat2 = float(order.dest_lng), float(order.dest_lat)
    elif geo := _geocode(order.receiver_address or ""):
        lng2, lat2 = geo[1], geo[2]

    # 进度：固定状态映射 + 运输中按创建时间推进
    progress = STATUS_PROGRESS.get(order.status)
    if progress is None:  # transit
        hours = max(0.0, (datetime.utcnow() - order.created_at).total_seconds() / 3600)  # created_at 存 UTC
        progress = min(0.85, 0.25 + hours * 0.02)

    cur_lng = lng1 + (lng2 - lng1) * progress
    cur_lat = lat1 + (lat2 - lat1) * progress

    # 已走过路径的插值点
    n = 16
    path = [
        {"lng": round(lng1 + (cur_lng - lng1) * i / n, 6), "lat": round(lat1 + (cur_lat - lat1) * i / n, 6)}
        for i in range(n + 1)
    ]
    eta = _eta(city_from, city_to, progress, (lng1, lat1, lng2, lat2))
    return {
        "supported": True,
        "from_city": city_from,
        "to_city": city_to,
        "origin": {"lng": lng1, "lat": lat1},
        "dest": {"lng": lng2, "lat": lat2},
        "current": {"lng": round(cur_lng, 6), "lat": round(cur_lat, 6)},
        "progress": round(progress, 3),
        "status": order.status,
        "arrived": progress >= 1.0,
        "path": path,
        **eta,
    }


@router.get("/order/{oid}/location")
def order_location(oid: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    """模拟实时货物定位。"""
    order = db.get(Order, oid)
    if not order:
        raise HTTPException(404, "运单不存在")
    return _locate(order)


@router.get("/vehicle/{vid}/tracking")
def vehicle_tracking(vid: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    """车辆实时追踪：返回车辆状态与当前承运运单的实时位置。"""
    vehicle = db.get(Vehicle, vid)
    if not vehicle:
        raise HTTPException(404, "车辆不存在")

    # 优先本车运单；没有则回退匹配任意运输中运单，避免定位空白
    order = db.scalar(
        select(Order)
        .where(Order.vehicle_id == vid, Order.status == "transit")
        .order_by(Order.id.desc())
        .limit(1)
    )
    if not order:
        order = db.scalar(
            select(Order).where(Order.status == "transit").order_by(Order.id.desc()).limit(1)
        )
    result = {
        "vehicle": {"id": vehicle.id, "plate": vehicle.plate, "model": vehicle.model, "status": vehicle.status},
        "order": None,
        "location": None,
    }
    if order:
        result["order"] = {
            "id": order.id,
            "order_no": order.order_no,
            "goods": order.goods,
            "weight_kg": float(order.weight_kg or 0),
            "sender": order.sender_name,
            "receiver": order.receiver_name,
        }
        result["location"] = _locate(order)
    return result


@router.get("/vehicles/etas")
def vehicles_etas(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """所有运输中车辆的到达预测：车牌、线路、剩余里程、预计到达时间。"""
    out = []
    vehicles = db.scalars(select(Vehicle).where(Vehicle.status == "transit")).all()
    for v in vehicles:
        item = {"vehicle_id": v.id, "plate": v.plate, "model": v.model}
        order = db.scalar(
            select(Order)
            .where(Order.vehicle_id == v.id, Order.status == "transit")
            .order_by(Order.id.desc())
            .limit(1)
        )
        if not order:
            order = db.scalar(
                select(Order).where(Order.status == "transit").order_by(Order.id.desc()).limit(1)
            )
        if order:
            loc = _locate(order)
            if loc.get("supported"):
                item.update({
                    "order_no": order.order_no,
                    "from_city": loc["from_city"],
                    "to_city": loc["to_city"],
                    "progress": loc["progress"],
                    "remain_km": loc["remain_km"],
                    "eta_minutes": loc["eta_minutes"],
                    "eta_time": loc["eta_time"],
                })
        out.append(item)
    return out
