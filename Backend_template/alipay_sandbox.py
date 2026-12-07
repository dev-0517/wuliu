"""支付宝沙箱支付支持：RSA2 签名/验签 + 手机网站支付跳转 URL 构造。

密钥通过环境变量注入（Docker run / compose 传入即可，不改代码）：
- ALI_APP_ID          沙箱 APPID（9021 开头）
- ALI_APP_PRIVATE_KEY 应用私钥（PKCS8，可带/不带 PEM 头尾）
- ALI_PUBLIC_KEY      支付宝公钥（异步通知验签用）
未配置时 pay 接口返回 configured=False，前端自动回落到收款码流程。
"""
import base64
import json
import os
import time
from urllib.parse import urlencode
from urllib.request import urlopen

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

ALI_APP_ID = os.environ.get("ALI_APP_ID", "")
ALI_APP_PRIVATE_KEY = os.environ.get("ALI_APP_PRIVATE_KEY", "")
ALI_PUBLIC_KEY = os.environ.get("ALI_PUBLIC_KEY", "")
GATEWAY = "https://openapi-sandbox.dl.alipaydev.com/gateway.do"
NOTIFY_URL = os.environ.get("ALI_NOTIFY_URL", "http://120.55.102.191/api/mobile/alipay/notify")
RETURN_URL = os.environ.get("ALI_RETURN_URL", "http://120.55.102.191/api/mobile/alipay/return")


def _wrap_pem(body: str, head: str, tail: str) -> str:
    body = body.strip()
    if "-----BEGIN" in body:
        return body
    lines = "\n".join(body[i:i + 64] for i in range(0, len(body), 64))
    return f"{head}\n{lines}\n{tail}"


def _private_key():
    pem = _wrap_pem(ALI_APP_PRIVATE_KEY, "-----BEGIN PRIVATE KEY-----", "-----END PRIVATE KEY-----")
    return serialization.load_pem_private_key(pem.encode(), password=None)


def _public_key():
    pem = _wrap_pem(ALI_PUBLIC_KEY, "-----BEGIN PUBLIC KEY-----", "-----END PUBLIC KEY-----")
    return serialization.load_pem_public_key(pem.encode())


def configured() -> bool:
    return bool(ALI_APP_ID and ALI_APP_PRIVATE_KEY and ALI_PUBLIC_KEY)


def _join(params: dict) -> str:
    """排序拼接（只排除 sign，sign_type 参与——支付宝官方规则）。"""
    items = sorted((k, v) for k, v in params.items() if k != "sign" and v not in (None, ""))
    return "&".join(f"{k}={v}" for k, v in items)


def sign(params: dict) -> str:
    """RSA2 签名：原始值（未 urlencode）排序拼接。"""
    data = _join(params).encode()
    sig = _private_key().sign(data, padding.PKCS1v15(), hashes.SHA256())
    return base64.b64encode(sig).decode()


def verify(params: dict) -> bool:
    """验签（异步通知/同步回跳）：签名串不含 sign 与 sign_type（支付宝官方规则）。"""
    sign_val = params.get("sign", "")
    items = sorted((k, v) for k, v in params.items()
                   if k not in ("sign", "sign_type") and v not in (None, ""))
    data = "&".join(f"{k}={v}" for k, v in items).encode()
    try:
        _public_key().verify(base64.b64decode(sign_val),
                             data,
                             padding.PKCS1v15(), hashes.SHA256())
        return True
    except Exception:
        return False


def build_pay_url(order_no: str, amount: float, subject: str, timestamp: str, wap: bool = True) -> str:
    """构造沙箱收银台跳转 URL。

    wap=True  -> alipay.trade.wap.pay  手机网站支付（移动端收银台）
    wap=False -> alipay.trade.page.pay 电脑网站支付（经典扫码+账号登录页）
    """
    params = {
        "app_id": ALI_APP_ID,
        "method": "alipay.trade.wap.pay" if wap else "alipay.trade.page.pay",
        "format": "JSON",
        "charset": "utf-8",
        "sign_type": "RSA2",
        "timestamp": timestamp,
        "version": "1.0",
        "notify_url": NOTIFY_URL,
        "return_url": RETURN_URL,
        "biz_content": json.dumps({
            "out_trade_no": order_no,
            "total_amount": f"{amount:.2f}",
            "subject": subject[:60],
            "product_code": "QUICK_WAP_WAY" if wap else "FAST_INSTANT_TRADE_PAY",
        }, ensure_ascii=False),
    }
    params["sign"] = sign(params)
    return GATEWAY + "?" + urlencode(params)


def precreate_qr(order_no: str, amount: float, subject: str) -> str:
    """当面付预下单，返回支付宝二维码串（qr.alipay.com/...）。

    不依赖沙箱收银台的二维码图片服务（该服务常报「二维码太忙」）。
    """
    params = {
        "app_id": ALI_APP_ID,
        "method": "alipay.trade.precreate",
        "format": "JSON",
        "charset": "utf-8",
        "sign_type": "RSA2",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "version": "1.0",
        "notify_url": NOTIFY_URL,
        "biz_content": json.dumps({
            "out_trade_no": order_no,
            "total_amount": f"{amount:.2f}",
            "subject": subject[:60],
        }, ensure_ascii=False),
    }
    params["sign"] = sign(params)
    with urlopen(GATEWAY + "?" + urlencode(params), timeout=30) as resp:
        data = json.loads(resp.read().decode())
    result = data.get("alipay_trade_precreate_response", {})
    if result.get("code") != "10000" or not result.get("qr_code"):
        raise RuntimeError(f"预下单失败: {result.get('msg')} / {result.get('sub_msg', '')}")
    return result["qr_code"]
