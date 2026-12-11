import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

import models  # noqa: F401  确保模型注册到 metadata
from config import CORS_ORIGINS
from db import Base, SessionLocal, engine
from routers import ai, album, analytics, auth, chat, map as map_router, mobile, orders, resources, reviews, stats
from realtime import router as realtime_router
from seed import ensure_extra_fleet, seed


_INIT_LOCK = threading.Lock()
_INIT_DONE = False


def init_db(retries: int = 30, delay: int = 2) -> None:
    """容器启动时数据库可能还没就绪，仅对连接失败重试；建表与种子数据只跑一次。

    serve.py 用两个 uvicorn.Server（HTTP+HTTPS）跑同一 app，lifespan 会触发两次，
    必须用锁+标记保证 create_all 只执行一次，否则 MySQL 并发 DDL 会报
    "Table was skipped ... concurrent DDL" 导致启动失败、HTTPS 线程退出。
    """
    global _INIT_DONE
    with _INIT_LOCK:
        if _INIT_DONE:
            return
        _init_db_inner(retries, delay)
        _INIT_DONE = True


def _init_db_inner(retries: int = 30, delay: int = 2) -> None:
    for attempt in range(retries):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            break
        except Exception as exc:  # noqa: BLE001
            if attempt == retries - 1:
                raise
            print(f"[init] 数据库未就绪，{delay}s 后重试（{attempt + 1}/{retries}）：{exc}")
            time.sleep(delay)

    try:
        Base.metadata.create_all(bind=engine)
    except Exception as exc:  # noqa: BLE001  表已存在等竞态不致命
        print(f"[init] create_all 跳过（已存在或并发）：{exc}")
    from migrate import migrate_columns
    migrate_columns()
    with SessionLocal() as db:
        try:
            seed(db)
            ensure_extra_fleet(db)
            # AI 知识库种子（幂等，表为空时才灌入）
            try:
                from routers.ai import ensure_knowledge
                ensure_knowledge(db)
            except Exception as exc:  # noqa: BLE001
                print(f"[init] 知识库初始化跳过：{exc}")
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            print(f"[init] 种子数据写入失败（不影响服务启动）：{exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="物流管理系统 API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(resources.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(stats.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(ai.router, prefix="/api")
app.include_router(map_router.router, prefix="/api")
app.include_router(mobile.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(album.router, prefix="/api")
app.include_router(reviews.router, prefix="/api")
from routers import payments, features, shop, benefits
app.include_router(payments.router, prefix="/api")
app.include_router(realtime_router, prefix="/api")
app.include_router(features.router, prefix="/api")
app.include_router(shop.router, prefix="/api")
app.include_router(benefits.router, prefix="/api")


@app.get("/api/health")
def health():
    db_ok = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "db": db_ok, "service": "logistics"}
