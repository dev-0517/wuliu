from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default="operator")  # admin / operator（后台权限）
    account_type: Mapped[str] = mapped_column(String(20), default="app")  # app=APP用户 / staff=后台账号
    active: Mapped[int] = mapped_column(Integer, default=1)            # 1 启用 / 0 停用
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    # —— 用户端 APP 资料与绑定（2026-11 新增，靠 migrate_columns 自动补列）——
    display_name: Mapped[str] = mapped_column(String(50), default="")      # 昵称
    avatar: Mapped[str] = mapped_column(Text, default="")                  # 头像 base64 dataURL
    bound_phone: Mapped[str] = mapped_column(String(20), default="")       # 绑定手机号
    bound_wechat: Mapped[str] = mapped_column(String(80), default="")      # 绑定微信昵称
    bound_qq: Mapped[str] = mapped_column(String(80), default="")          # 绑定 QQ 昵称
    points: Mapped[int] = mapped_column(Integer, default=0)                # 会员积分（下单/评价获得）
    balance: Mapped[float] = mapped_column(Numeric(10, 2), default=0)      # 账户余额（充值到账，元）
    common_send: Mapped[str] = mapped_column(Text, default="")             # 常用寄件信息 JSON（一键填充）
    common_pickup: Mapped[str] = mapped_column(Text, default="")           # 常用取件信息 JSON（一键填充）


class Branch(Base):
    __tablename__ = "branches"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    city: Mapped[str] = mapped_column(String(50))
    address: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(30), default="")


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(primary_key=True)
    plate: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    model: Mapped[str] = mapped_column(String(60), default="")
    capacity_kg: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="idle")  # idle/transit/maintenance
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.id"), nullable=True)


class Driver(Base):
    __tablename__ = "drivers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    phone: Mapped[str] = mapped_column(String(30), default="")
    license_no: Mapped[str] = mapped_column(String(40), default="")
    status: Mapped[str] = mapped_column(String(20), default="available")  # available/driving/rest
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.id"), nullable=True)
    # 司机实时位置（上门取件就近派单用），由司机端定时上报
    lng: Mapped[float | None] = mapped_column(Numeric(10, 6), nullable=True)
    lat: Mapped[float | None] = mapped_column(Numeric(10, 6), nullable=True)
    last_location_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    sender_name: Mapped[str] = mapped_column(String(50))
    sender_phone: Mapped[str] = mapped_column(String(30), default="")
    sender_address: Mapped[str] = mapped_column(String(200), default="")
    receiver_name: Mapped[str] = mapped_column(String(50))
    receiver_phone: Mapped[str] = mapped_column(String(30), default="")
    receiver_address: Mapped[str] = mapped_column(String(200), default="")
    origin_branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.id"), nullable=True)
    dest_branch_id: Mapped[int | None] = mapped_column(ForeignKey("branches.id"), nullable=True)
    # 用户填写地址真实解析得到的经纬度（高德 GCJ-02），为空时回退到网点城市估算
    origin_lng: Mapped[float | None] = mapped_column(Numeric(10, 6), nullable=True)
    origin_lat: Mapped[float | None] = mapped_column(Numeric(10, 6), nullable=True)
    dest_lng: Mapped[float | None] = mapped_column(Numeric(10, 6), nullable=True)
    dest_lat: Mapped[float | None] = mapped_column(Numeric(10, 6), nullable=True)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.id"), nullable=True)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id"), nullable=True)
    goods: Mapped[str] = mapped_column(String(120), default="")
    quantity: Mapped[int] = mapped_column(Integer, default=1)  # 购买数量
    spec: Mapped[str] = mapped_column(String(60), default="")   # 规格（如颜色/尺码）
    weight_kg: Mapped[float] = mapped_column(Numeric(10, 2), default=0)
    coupon_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 下单使用的优惠券
    coupon_discount: Mapped[float] = mapped_column(Numeric(10, 2), default=0)  # 券抵扣金额（下单时锁定）
    settlement_status: Mapped[str] = mapped_column(String(20), default="unsettled")  # 担保结算：unsettled/settled/refunded
    pickup_code: Mapped[str] = mapped_column(String(20), default="")  # 驿站/快递柜取件码
    service_type: Mapped[str] = mapped_column(String(30), default="express")  # 寄件服务：express/logistics/errand/intl/coldchain/fresh/bulk/locker/station/cod
    # 上门取件智能派单：紧急程度 normal/urgent/critical，承运商 顺丰/邮政，派单说明
    urgency: Mapped[str] = mapped_column(String(10), default="normal")
    carrier: Mapped[str] = mapped_column(String(20), default="")
    dispatch_note: Mapped[str] = mapped_column(String(200), default="")
    pickup_type: Mapped[str] = mapped_column(String(20), default="station")  # station 网点自送 / door 上门取件
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    remark: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    tracks: Mapped[list["Track"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="Track.id"
    )


class Track(Base):
    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20))
    location: Mapped[str] = mapped_column(String(100), default="")
    note: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    order: Mapped[Order] = relationship(back_populates="tracks")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    emoji: Mapped[str] = mapped_column(String(10), default="📦")
    desc: Mapped[str] = mapped_column(String(200), default="")
    price: Mapped[float] = mapped_column(Numeric(10, 2), default=0)
    color: Mapped[str] = mapped_column(String(20), default="#e0f2fe")  # 卡片底色
    stock: Mapped[int] = mapped_column(Integer, default=999)
    image: Mapped[str] = mapped_column(String(300), default="")        # 商品真实图片 URL
    detail: Mapped[str] = mapped_column(Text, default="")              # 商品详细介绍
    banners: Mapped[str] = mapped_column(Text, default="")             # 轮播图 URL，JSON 数组字符串
    active: Mapped[int] = mapped_column(Integer, default=1)            # 1=上架，0=下架
    sales: Mapped[int] = mapped_column(Integer, default=0)             # 销量（下单累加，供销量排序）


class Payment(Base):
    """商城支付记录：用户扫码付款后生成待审核记录，管理员批准后派发货物。"""
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    method: Mapped[str] = mapped_column(String(20))             # wechat / alipay
    amount: Mapped[float] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(String(20), default="paid")  # paid=已付款待审核 / approved / rejected
    verified: Mapped[int] = mapped_column(Integer, default=0)       # 1=支付宝验签到账，可自动审核
    review_source: Mapped[str] = mapped_column(String(20), default="manual")  # system / manual
    review_note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    order: Mapped[Order] = relationship()
    user: Mapped[User] = relationship()


class Review(Base):
    """订单评价：可评价商品或司机，同一订单同一类型只能评价一次。"""
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    target_type: Mapped[str] = mapped_column(String(20), index=True)  # product / driver
    target_id: Mapped[int] = mapped_column(index=True)
    rating: Mapped[int] = mapped_column(Integer, default=5)            # 1~5，>=4 为好评
    content: Mapped[str] = mapped_column(Text, default="")
    images: Mapped[str] = mapped_column(Text, default="")              # 带图评价：图片URL的JSON数组
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Message(Base):
    """用户间聊天消息；receiver_id=0 表示 AI 助手会话。"""
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    sender_id: Mapped[int] = mapped_column(index=True)      # 发送者 id，0=AI 助手（不设外键）
    receiver_id: Mapped[int] = mapped_column(index=True)   # 对方用户 id，0=AI 助手
    content: Mapped[str] = mapped_column(Text, default="")   # 文本 / 文件说明
    msg_type: Mapped[str] = mapped_column(String(20), default="text")  # text/image/video/file/ai
    file_url: Mapped[str] = mapped_column(String(500), default="")
    file_name: Mapped[str] = mapped_column(String(200), default="")
    is_read: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    deleted_by: Mapped[str] = mapped_column(String(64), default="")  # 逗号分隔的用户 id，谁删了这条消息（仅自己不可见）


class Friend(Base):
    """双向好友关系：每对好友存两条记录，便于按 user_id 查询。"""
    __tablename__ = "friends"
    __table_args__ = (UniqueConstraint("user_id", "friend_id", name="uq_friend_pair"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)
    friend_id: Mapped[int] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active / deleted
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class FriendRequest(Base):
    """好友申请：status = pending / accepted / rejected。"""
    __tablename__ = "friend_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(index=True)
    target_id: Mapped[int] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    note: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Photo(Base):
    """个人相册：用户上传的生活照片/视频，可对特定用户隐藏。"""
    __tablename__ = "photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)          # 相册主人（不设外键）
    url: Mapped[str] = mapped_column(String(500), default="")  # /static/uploads/album/{uid}/xx
    media_type: Mapped[str] = mapped_column(String(10), default="image")  # image/video
    hidden_to: Mapped[str] = mapped_column(String(500), default="")  # 逗号分隔的用户 id，对其隐藏
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AiSession(Base):
    """AI 助手会话：对话历史上云，按用户隔离，跨设备保留。"""
    __tablename__ = "ai_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(100), default="新对话")
    human_mode: Mapped[int] = mapped_column(Integer, default=0)  # 1=已转人工，由客服接管
    agent_unread: Mapped[int] = mapped_column(Integer, default=0)  # 客服回复未读数，用户查看后清零
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AiMessage(Base):
    """AI 助手消息：user/assistant/agent(客服人工回复)，关联会话。"""
    __tablename__ = "ai_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(index=True)
    role: Mapped[str] = mapped_column(String(20), default="user")
    content: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AiKnowledge(Base):
    """AI 知识库：业务问答条目，RAG 检索注入回答，让答案有据可依。"""
    __tablename__ = "ai_knowledge"

    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(50), default="业务")
    question: Mapped[str] = mapped_column(String(300), default="")
    answer: Mapped[str] = mapped_column(Text, default="")
    keywords: Mapped[str] = mapped_column(String(300), default="")  # 逗号分隔，辅助检索
    enabled: Mapped[int] = mapped_column(Integer, default=1)
    embedding: Mapped[str] = mapped_column(Text, default="")  # 向量 JSON 数组，供语义检索


class AiFeedback(Base):
    """AI 回答反馈：点赞/点踩，形成优化闭环。"""
    __tablename__ = "ai_feedback"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)
    message_id: Mapped[int] = mapped_column(index=True)
    rating: Mapped[str] = mapped_column(String(10), default="up")  # up / down
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AiAudit(Base):
    """AI 操作审计：记录每次问答的用户、意图、工具、耗时、token，便于追溯与统计。"""
    __tablename__ = "ai_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True, default=0)
    username: Mapped[str] = mapped_column(String(50), default="")
    intent: Mapped[str] = mapped_column(String(20), default="general")
    question: Mapped[str] = mapped_column(Text, default="")
    tools: Mapped[str] = mapped_column(Text, default="")  # JSON 数组：工具名
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    tokens: Mapped[int] = mapped_column(Integer, default=0)
    model: Mapped[str] = mapped_column(String(50), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Notification(Base):
    """站内通知：订单状态变更、客服回复等主动提醒，APP 通知栏展示。"""
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)
    type: Mapped[str] = mapped_column(String(30), default="order")  # order / agent / system
    title: Mapped[str] = mapped_column(String(100), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    order_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_read: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)


class AgentTemplate(Base):
    """客服快捷回复模板：后台维护，客服一键插入。"""
    __tablename__ = "agent_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(50), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    sort: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[int] = mapped_column(Integer, default=1)


class AgentRating(Base):
    """客服满意度评价：用户对人工客服回复打分。"""
    __tablename__ = "agent_ratings"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(index=True)
    message_id: Mapped[int] = mapped_column(index=True)
    user_id: Mapped[int] = mapped_column(index=True)
    rating: Mapped[int] = mapped_column(Integer, default=5)  # 1~5
    tags: Mapped[str] = mapped_column(String(200), default="")  # 逗号分隔
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class PointLog(Base):
    """积分流水：下单/评价获得，兑换消耗。"""
    __tablename__ = "point_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)
    change: Mapped[int] = mapped_column(Integer, default=0)  # 正数获得 / 负数消耗
    reason: Mapped[str] = mapped_column(String(100), default="")
    balance: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class PointOrder(Base):
    """积分购买订单：支付宝沙箱当面付，验签回调后幂等到账。"""
    __tablename__ = "point_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    points: Mapped[int] = mapped_column(Integer, default=0)
    amount: Mapped[float] = mapped_column(Numeric(10, 2), default=0)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending / paid
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)


class Coupon(Base):
    """优惠券：积分兑换生成，下单时选用，支付审核后核销。"""
    __tablename__ = "coupons"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    amount: Mapped[float] = mapped_column(Numeric(10, 2))       # 抵扣金额（元）
    cost_points: Mapped[int] = mapped_column(Integer, default=0)  # 兑换花费积分
    source: Mapped[str] = mapped_column(String(20), default="redeem")  # redeem/claim/bonus/pack
    status: Mapped[str] = mapped_column(String(20), default="unused", index=True)  # unused/used
    order_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 核销关联订单
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CouponTemplate(Base):
    """领券中心券模板：免费领 / 积分兑 / 现金抢购，领取后生成 Coupon。"""
    __tablename__ = "coupon_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(80), default="")
    desc: Mapped[str] = mapped_column(String(120), default="")
    amount: Mapped[float] = mapped_column(Numeric(10, 2), default=0)       # 抵扣金额
    kind: Mapped[str] = mapped_column(String(20), default="free")  # free/points/cash
    cost_points: Mapped[int] = mapped_column(Integer, default=0)   # kind=points 时花费积分
    price: Mapped[float] = mapped_column(Numeric(10, 2), default=0)  # kind=cash 时售价
    total: Mapped[int] = mapped_column(Integer, default=0)         # 0=不限量
    claimed: Mapped[int] = mapped_column(Integer, default=0)
    per_user: Mapped[int] = mapped_column(Integer, default=1)      # 每人限领
    enabled: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class RechargeOrder(Base):
    """余额充值订单：支付宝沙箱收银台，验签回调后幂等到账并返积分/券。"""
    __tablename__ = "recharge_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    amount: Mapped[float] = mapped_column(Numeric(10, 2), default=0)
    bonus_points: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending/paid
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)


class ErrorLog(Base):
    """错误日志：线上异常汇总，供监控页展示（轻量，不接外部日志系统）。"""
    __tablename__ = "error_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    level: Mapped[str] = mapped_column(String(20), default="error")
    source: Mapped[str] = mapped_column(String(100), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)


class AgentSetting(Base):
    """客服在线状态配置（单行 id=1），后台切换。"""
    __tablename__ = "agent_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    online: Mapped[int] = mapped_column(Integer, default=1)
    notice: Mapped[str] = mapped_column(String(200), default="客服在线，请随时提问")


class Cart(Base):
    """购物车：用户多商品暂存，支持数量与规格，结算时批量下单。"""
    __tablename__ = "cart"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    product_id: Mapped[int] = mapped_column(Integer, index=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    spec: Mapped[str] = mapped_column(String(60), default="")
    selected: Mapped[int] = mapped_column(Integer, default=1)  # 1=勾选结算
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Address(Base):
    """收货地址簿：多地址 + 默认地址，下单可直接选取。"""
    __tablename__ = "addresses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    label: Mapped[str] = mapped_column(String(20), default="家")  # 家/公司/学校
    receiver_name: Mapped[str] = mapped_column(String(50), default="")
    phone: Mapped[str] = mapped_column(String(20), default="")
    address: Mapped[str] = mapped_column(String(200), default="")
    lng: Mapped[float | None] = mapped_column(Numeric(10, 6), nullable=True)
    lat: Mapped[float | None] = mapped_column(Numeric(10, 6), nullable=True)
    is_default: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AfterSale(Base):
    """售后工单：退款/退货退款/换货，逆向物流与资金退回的记录载体。"""
    __tablename__ = "after_sales"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    kind: Mapped[str] = mapped_column(String(20), default="refund")  # refund/return/exchange
    reason: Mapped[str] = mapped_column(String(300), default="")
    amount: Mapped[float] = mapped_column(Numeric(10, 2), default=0)  # 申请退款金额
    images: Mapped[str] = mapped_column(Text, default="")            # 凭证图JSON数组
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)  # pending/approved/rejected/completed
    handle_note: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
    handled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Settlement(Base):
    """担保交易结算：签收后资金才从平台划给商家，退款则标记退回。"""
    __tablename__ = "settlements"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)  # 商家/收款方（演示为下单用户）
    amount: Mapped[float] = mapped_column(Numeric(10, 2), default=0)
    status: Mapped[str] = mapped_column(String(20), default="holding", index=True)  # holding/settled/refunded
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    settled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
