from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from config import DATABASE_URL

# 数据库统一存北京时间（连接层已设 +08:00），应用侧取当前北京时间用这个
_BJT = timezone(timedelta(hours=8))


def bj_now() -> datetime:
    return datetime.now(_BJT).replace(tzinfo=None)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=1800,
    connect_args=connect_args,
)

# 统一会话时区为北京时间，保证 NOW()/created_at 不受服务器 UTC 时区影响
if DATABASE_URL.startswith("mysql"):
    @event.listens_for(engine, "connect")
    def _set_tz(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("SET time_zone = '+08:00'")
        cur.close()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
