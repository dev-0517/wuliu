import os

import uvicorn
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from config import APP_DIST, FRONTEND_DIST
from main import app

# 后端静态资源（收款码图片等），必须在 SPA 挂载之前
app.mount("/static", StaticFiles(directory=str(
    __import__("pathlib").Path(__file__).parent / "static")), name="static")


class HttpsRedirect(BaseHTTPMiddleware):
    """摄像头需 HTTPS：页面类请求自动跳 https；/api 接口（含支付宝回调）保持原协议。"""

    async def dispatch(self, request, call_next):
        if request.scope.get("type") == "websocket":
            return await call_next(request)  # WebSocket 握手不经过 HTTP 重定向
        if request.url.scheme == "http":
            host = (request.headers.get("host") or "").split(":")[0]
            path = request.url.path
            internal = host in ("127.0.0.1", "localhost", "0.0.0.0")
            if not internal and not path.startswith("/api/"):
                url = str(request.url).replace("http://", "https://", 1)
                return RedirectResponse(url, status_code=307)
        return await call_next(request)


app.add_middleware(HttpsRedirect)


class SPAStaticFiles(StaticFiles):
    """前端为单页应用，未命中的路径回退到 index.html。"""

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except Exception:
            index = os.path.join(self.directory, "index.html")
            if os.path.isfile(index):
                return FileResponse(index)
            raise


# 用户端 APP（/app 路径，需在根路径之前挂载）
if APP_DIST.is_dir():
    app.mount("/app", SPAStaticFiles(directory=str(APP_DIST), html=True), name="app")
else:
    print(f"[warn] 未找到用户端 APP 产物目录：{APP_DIST}")

if FRONTEND_DIST.is_dir():
    app.mount("/", SPAStaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
else:
    print(f"[warn] 未找到前端产物目录：{FRONTEND_DIST}")


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    ssl_cert = os.getenv("SSL_CERTFILE", "/app/ssl/server.crt")
    ssl_key = os.getenv("SSL_KEYFILE", "/app/ssl/server.key")
    if os.path.isfile(ssl_cert) and os.path.isfile(ssl_key):
        import threading

        def run_ssl():
            cfg = uvicorn.Config(app, host="0.0.0.0", port=8443,
                                 ssl_certfile=ssl_cert, ssl_keyfile=ssl_key,
                                 log_level="warning")
            uvicorn.Server(cfg).run()

        threading.Thread(target=run_ssl, daemon=True).start()
        print("[ssl] HTTPS listening on 8443")
    uvicorn.run(app, host="0.0.0.0", port=port)
