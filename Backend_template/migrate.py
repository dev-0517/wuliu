# -*- coding: utf-8 -*-
"""轻量迁移：对已存在的表自动补充新增列（create_all 不会改已有表）。"""
import sqlalchemy

from db import Base, engine
from models import Payment, Product, User  # noqa: F401 确保所有表已注册

# 表名 -> {列名: DDL 类型片段}
NEW_COLUMNS = {
    "users": {
        "active": "INT DEFAULT 1",
        "account_type": "VARCHAR(20) DEFAULT 'app'",
        "display_name": "VARCHAR(50)",
        "avatar": "TEXT",
        "bound_phone": "VARCHAR(20)",
        "bound_wechat": "VARCHAR(80)",
        "bound_qq": "VARCHAR(80)",
        "points": "INT DEFAULT 0",
        "balance": "DECIMAL(10,2) DEFAULT 0",
        "common_send": "TEXT",
        "common_pickup": "TEXT",
    },
    "products": {
        "image": "VARCHAR(300)",
        "detail": "TEXT",
        "banners": "TEXT",
        "active": "INT DEFAULT 1",
        "sales": "INT DEFAULT 0",
    },
    "orders": {
        "origin_lng": "DECIMAL(10,6)",
        "origin_lat": "DECIMAL(10,6)",
        "dest_lng": "DECIMAL(10,6)",
        "dest_lat": "DECIMAL(10,6)",
        "coupon_id": "INT",
        "coupon_discount": "DECIMAL(10,2) DEFAULT 0",
        "quantity": "INT DEFAULT 1",
        "spec": "VARCHAR(60)",
        "settlement_status": "VARCHAR(20) DEFAULT 'unsettled'",
        "pickup_code": "VARCHAR(20)",
        "service_type": "VARCHAR(30) DEFAULT 'express'",
        "urgency": "VARCHAR(10) DEFAULT 'normal'",
        "carrier": "VARCHAR(20) DEFAULT ''",
        "dispatch_note": "VARCHAR(200) DEFAULT ''",
        "pickup_type": "VARCHAR(20) DEFAULT 'station'",
    },
    "drivers": {
        "lng": "DECIMAL(10,6)",
        "lat": "DECIMAL(10,6)",
        "last_location_at": "DATETIME",
    },
    "coupons": {
        "source": "VARCHAR(20) DEFAULT 'redeem'",
    },
    "reviews": {
        "images": "TEXT",
    },
    "payments": {
        "verified": "INT DEFAULT 0",
        "review_source": "VARCHAR(20) DEFAULT 'manual'",
        "review_note": "VARCHAR(200)",
    },
    "ai_knowledge": {
        "embedding": "TEXT",
    },
    "ai_sessions": {
        "human_mode": "INT DEFAULT 0",
        "agent_unread": "INT DEFAULT 0",
    },
}


def migrate_columns() -> None:
    insp = sqlalchemy.inspect(engine)
    added_account_type = False
    with engine.begin() as conn:
        for table, cols in NEW_COLUMNS.items():
            if table not in insp.get_table_names():
                continue
            existing = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols.items():
                if name not in existing:
                    try:
                        conn.execute(sqlalchemy.text(
                            f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                    except Exception as exc:  # 并发/重启导致列已存在时忽略，保证幂等
                        if "Duplicate column" not in str(exc):
                            raise
                    if name == "account_type" and table == "users":
                        added_account_type = True
    if added_account_type:
        migrate_account_types()   # 只在首次补列时回填历史账号
    backfill_bound_phones()       # 手机号账号默认绑定手机号（幂等）


# 历史数据里没有账号类型，按已知后台账号回填；其余默认 APP 用户
STAFF_USERNAMES = {
    "admin", "operator", "111", "llll", "lll", "llliii", "csy",
    "13912345678", "18135723304", "19933821381",
}


def migrate_account_types() -> None:
    with engine.begin() as conn:
        conn.execute(sqlalchemy.text(
            "UPDATE users SET account_type='staff' WHERE role='admin' OR username IN :names"
        ).bindparams(names=tuple(STAFF_USERNAMES)))


def backfill_bound_phones() -> None:
    """历史手机号账号：用户名为 11 位手机号且未绑定手机的，回填为用户名。"""
    import re as _re
    with engine.begin() as conn:
        rows = conn.execute(sqlalchemy.text(
            "SELECT id, username FROM users WHERE bound_phone IS NULL OR bound_phone=''"
        )).fetchall()
        for uid, username in rows:
            if username and _re.fullmatch(r"1\d{10}", str(username)):
                conn.execute(sqlalchemy.text(
                    "UPDATE users SET bound_phone=:p WHERE id=:id"
                ).bindparams(p=username, id=uid))


def migrate_tables() -> None:
    Base.metadata.create_all(bind=engine)   # 新表（如 payments）
    migrate_columns()                       # 旧表补新列（首次补 account_type 时回填）
    backfill_bound_phones()                 # 手机号账号默认绑定手机号
