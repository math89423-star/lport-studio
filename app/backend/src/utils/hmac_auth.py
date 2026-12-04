"""
L-Port HMAC 签名工具

用于 L-Port Backend ↔ Daemon 通信的请求签名与验证。
防止中间人攻击和重放攻击。
"""

import hashlib
import hmac
import time
import os


HMAC_SECRET = os.environ.get('LPORT_HMAC_SECRET', 'lport-default-hmac-secret')
TIMESTAMP_TOLERANCE = 300  # 5 分钟容差


def sign_request(body: bytes = b'') -> dict:
    ts = str(int(time.time()))
    payload = ts.encode() + body
    sig = hmac.new(HMAC_SECRET.encode(), payload, hashlib.sha256).hexdigest()
    return {'X-LPort-Timestamp': ts, 'X-LPort-Signature': sig}


def signed_urlopen(url: str, data: bytes = None, method: str = None, timeout: int = 10):
    import urllib.request
    body = data or b''
    headers = sign_request(body)
    headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    return urllib.request.urlopen(req, timeout=timeout)


def verify_request(headers: dict, body: bytes = b'') -> bool:
    ts = headers.get('X-LPort-Timestamp', '')
    sig = headers.get('X-LPort-Signature', '')
    if not ts or not sig:
        return False
    try:
        if abs(time.time() - int(ts)) > TIMESTAMP_TOLERANCE:
            return False
    except ValueError:
        return False
    expected = hmac.new(HMAC_SECRET.encode(), ts.encode() + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)
