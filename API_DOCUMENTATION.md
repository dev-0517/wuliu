智运到家 · 后端 API 接口文档
========================================
生成时间：2026-12-11
技术栈：FastAPI + SQLAlchemy + MySQL8（线上）/ SQLite（本地开发）
在线文档：https://120.55.102.191/docs （FastAPI 自动生成 Swagger UI，可交互调试）

一、鉴权方式
----------------------------------------
1. 除登录/注册/短信/支付宝回调/监控错误上报外，所有接口需带请求头：
   Authorization: Bearer <token>
2. token 由 /api/auth/login 或 /api/auth/phone-login 返回，JWT（HS256），含用户 id/角色/过期时间。
3. 后台账号 account_type=staff（或 role=admin）才能访问管理类接口；APP 用户 account_type=app。
4. WebSocket：wss://<host>/api/ws?token=<token>，握手用同一个 JWT，断线自动重连（前端 realtime.js）。

二、接口清单（共 12 个路由模块）
----------------------------------------

【认证 auth】/api/auth
  POST   /login                  账号密码登录，返回 token
  POST   /register               注册 APP 用户
  POST   /sms/send               发送短信验证码
  POST   /phone-login            手机号+验证码登录
  POST   /qr/create              创建扫码登录二维码（真 PNG + 公网确认 URL）
  GET    /qr/poll                轮询扫码登录状态
  POST   /qr/confirm             手机端确认扫码登录
  GET    /me                     当前登录用户信息
  GET    /admin/users            后台用户列表（staff）
  POST   /admin/users            新建后台用户（staff）
  PUT    /admin/users/{uid}      编辑用户（staff）
  POST   /admin/users/{uid}/reset-password  重置密码（staff）
  DELETE /admin/users/{uid}      删除用户（staff）

【资源 resources】（无前缀）
  GET/POST/PUT/DELETE  /api/branches   网点管理（{id}/detail 为详情）
  GET/POST/PUT/DELETE  /api/vehicles   车辆管理
  GET/POST/PUT/DELETE  /api/drivers    司机管理

【运单 orders】/api/orders
  GET    ''                      运单分页列表
  POST   ''                      新建运单
  GET    /{oid}                  运单详情
  PUT    /{oid}                  编辑运单
  POST   /{oid}/status           变更状态（派单/运输/签收，签收自动送20积分+通知）
  GET    /{oid}/tracks           物流轨迹
  DELETE /{oid}                  删除运单（admin）

【统计 stats / 数据分析 analytics】
  GET    /api/stats              运营总览统计
  GET    /api/analytics/overview?days=N   平台趋势/对比/预警/商品汇总
  GET    /api/analytics/mine     当前用户个人数据（APP 数据隔离）
  GET    /api/analytics/export   导出 CSV
  POST   /api/analytics/summary  AI 生成运营总结

【支付 payments】/api/payments
  GET    ''                      支付记录列表
  POST   /auto-review            批量自动审核
  GET    /{pid}/detail           支付详情
  POST   /{pid}/approve          人工通过（派单+通知+送积分）
  POST   /{pid}/reject           人工驳回

【用户端 mobile】/api/mobile
  GET    /products               商品列表
  GET/POST/PUT/DELETE /admin/products  商品管理（staff，含轮播/上下架）
  POST   /buy/{pid}              商城下单（收货信息+真实坐标）
  GET    /my-orders              我的快递（按手机号匹配归属）
  GET    /my-orders/{oid}        快递详情
  GET    /my-orders/{oid}/tracks 物流轨迹
  GET    /my-orders/{oid}/map    订单地图（真实坐标+进度估算）
  DELETE /my-orders/{oid}        删除我的订单
  POST   /send                   寄件
  GET    /nearby                 附近网点（高德定位）
  POST   /pay/{oid}              选择支付方式返回收款码
  POST   /pay-confirm/{oid}      声明已付款，生成待审核记录
  GET    /alipay/pay/{oid}       支付宝沙箱收银台跳转（手机/电脑分流）
  GET    /alipay/qr/{oid}        当面付二维码
  POST   /alipay/notify          支付宝异步回调（验签+幂等记账）
  GET    /alipay/return          支付回跳
  GET    /alipay/status/{oid}    支付状态查询
  GET    /my-payments            我的支付记录
  POST   /cancel/{oid}           取消订单
  GET    /ip-locate              IP 定位
  GET/POST /profile              个人资料
  POST   /bind/phone             绑定手机号
  POST   /bind/social            绑定微信/QQ
  GET    /album/{uid}            个人相册
  POST   /album/upload           上传相册
  POST   /album/hide/{photo_id}  设置相册可见范围
  DELETE /album/{photo_id}       删除相册

【聊天 chat】/api/mobile/chat
  GET    /contacts               联系人列表
  GET    /search                 搜索用户（二维码/手机号）
  POST   /friend/request/{pid}   发好友申请
  GET    /friend/requests        好友申请列表
  POST   /friend/handle/{rid}    处理好友申请
  POST   /friend/delete/{pid}    删除好友
  GET    /qrcode                 我的二维码 PNG
  GET    /conversations          会话列表（含未读数）
  GET    /messages/{peer_id}     聊天记录
  GET    /user-card/{peer_id}    用户名片
  POST   /send                   发消息（实时推 WebSocket）
  POST   /recall/{mid}           撤回（2分钟内）
  POST   /delete/{mid}           删除消息
  POST   /upload                 上传聊天文件

【AI 助手 ai】/api/ai
  POST   /ask                    同步问答（千问，含 RAG/分级/脱敏/审计）
  POST   /ask/stream             SSE 流式问答（含 tool 事件）
  POST   /chat                   工具调用版问答（Function Calling）
  POST   /ocr                    拍单识别（qwen-vl 视觉模型识别运单号）
  GET/POST/DELETE /sessions      会话管理
  GET    /history                云端对话历史（APP 跨设备续聊）
  GET    /conversations          全部用户会话（客服监控，staff）
  GET    /conversations/{sid}    单个会话完整问答（staff）
  POST   /human-mode             用户转人工 / 转回 AI
  GET    /human-mode             查询人工状态
  POST   /message                人工模式用户留言
  GET    /agent/pending          人工待办会话（staff）
  POST   /conversations/{sid}/reply  客服手动回复（推 WebSocket+通知，staff）
  GET    /agent/unread           客服回复未读数
  POST   /agent/read             标记客服回复已读
  POST   /feedback               点赞/点踩
  GET    /feedback/list          待优化清单（staff）
  GET    /audit                  AI 操作审计（staff）
  GET/POST/PUT/PATCH/DELETE /knowledge  知识库 CRUD（staff）

【地图 map】/api/map
  GET    /config                 高德 Key 配置
  GET    /order/{oid}/location   订单车辆位置（进度估算）
  GET    /vehicle/{vid}/tracking 车辆轨迹
  GET    /vehicles/etas          全部车辆 ETA

【评价 reviews】
  GET    /api/mobile/products/{pid}/stats  商品评价统计
  GET/POST /api/reviews         评价列表/发表评价（评价送10积分）

【增强功能 features】（本轮新增）
  GET    /api/notifications      站内通知列表（含未读数）
  POST   /api/notifications/read 标记通知已读
  GET/POST /api/agent/status     客服在线状态查询/设置（设置需 staff）
  POST   /api/agent/rate         客服满意度评价（1~5星）
  GET    /api/agent/ratings      客服评价统计（staff）
  GET/POST /api/agent/templates  快捷回复模板列表/新增（新增需 staff）
  DELETE /api/agent/templates/{tid}  删除模板（staff）
  GET    /api/points             我的积分与流水
  POST   /api/points/redeem      积分兑换权益
  GET    /api/monitor/overview   运营监控总览（staff）
  GET    /api/monitor/errors     错误日志（staff）
  POST   /api/monitor/errors     前端异常上报

【实时推送 realtime】
  WS     /api/ws?token=xxx       WebSocket 长连接（事件：chat/agent/order/notice/unread）
  GET    /api/ws/online          在线连接数（排障用）

【健康检查】
  GET    /api/health             服务与数据库健康状态

三、调用链示例
----------------------------------------
用户下单支付 → 支付宝回调 /alipay/notify 验签 → 生成 Payment(verified=1)
  → auto_review 自动通过 → _approve 派单 + 送积分 + 站内通知 + WebSocket 推送
  → APP 通知铃铛亮起 / 浏览器弹通知 → 用户点进运单看实时地图

用户转人工 → /ai/human-mode 置 human_mode=1 → /ai/message 留言
  → 后台「客服监控-人工待办」出现 → 客服 /conversations/{sid}/reply 回复
  → 写 role=agent 消息 + 未读+1 + WebSocket 推送 → APP 消息角标亮起
  → 用户进 AI 页自动已读 + 可对客服回复打星 → 后台「客服评价」汇总

四、统一约定
----------------------------------------
1. 时间：数据库统一存 UTC，展示层 +8 转北京时间（created_at 字段直接 +8）。
2. 权限：APP 用户只能查自己数据；平台整体数据仅 staff 可见；AI 的 scope=mine 严格隔离。
3. 幂等：支付回调、自动审核、迁移补列均幂等，重复调用不产生副作用。
4. 实时优先、轮询兜底：WebSocket 为主，前端保留低频轮询，断线不影响功能。
