"""统一 httpx client 工厂 —— async（LLM 客户端用）和 sync（Provider 用）。

信任环境：trust_env=True 让云端调用走 env 代理出站，本地地址靠 no_proxy 直连。
SSL 兼容：构建自定义 SSLContext，设置 OP_IGNORE_UNEXPECTED_EOF + TLSv1.2+。
"""

import os
import re
import ssl

import httpx

_OP_IGNORE_UNEXPECTED_EOF = getattr(ssl, "OP_IGNORE_UNEXPECTED_EOF", 0)


def sanitize_no_proxy_env() -> bool:
    """清掉 no_proxy/NO_PROXY 里会炸 httpx URL 解析的裸中括号条目（如 [::1]）。

    背景：httpx 0.28 在 trust_env=True 时把每条 no_proxy 按 URL 建 URLPattern，
    '[::1]' 会被切出 port=':1]' 直接抛 InvalidURL，导致 client 连构造都失败，
    本机所有 httpx 走代理的 LLM/VLM 调用全灭。裸 '::1' 本体保留，直连语义不变。
    幂等，可在进程启动时调用一次。
    """
    changed = False
    for var in ("no_proxy", "NO_PROXY"):
        val = os.environ.get(var)
        if not val:
            continue
        parts = [p.strip() for p in val.split(",")]
        kept = [p for p in parts if not re.fullmatch(r"\[[^\]]+\]", p)]
        if len(kept) != len(parts):
            os.environ[var] = ",".join(kept)
            changed = True
    return changed


def _build_ssl_context(verify: bool) -> ssl.SSLContext:
    """构建 SSL 上下文，兼容不规范的 TLS 服务端。"""
    ctx = ssl.create_default_context()
    if not verify:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if _OP_IGNORE_UNEXPECTED_EOF:
        ctx.options |= _OP_IGNORE_UNEXPECTED_EOF
    return ctx


def create_httpx_client(
    *,
    verify: bool = True,
    connect_timeout: float = 60.0,
    read_timeout: float = 600.0,
    write_timeout: float = 120.0,
    pool_timeout: float = 60.0,
    max_keepalive: int = 5,
    max_connections: int = 10,
) -> httpx.AsyncClient:
    """创建配置好 SSL 和超时的 httpx AsyncClient（LLM 客户端用）。

    签名与 visual_blueprint_system/ssl_utils.py 原始版本完全一致。
    """
    sanitize_no_proxy_env()
    ssl_ctx = _build_ssl_context(verify)
    return httpx.AsyncClient(
        timeout=httpx.Timeout(
            connect=connect_timeout,
            read=read_timeout,
            write=write_timeout,
            pool=pool_timeout,
        ),
        limits=httpx.Limits(
            max_keepalive_connections=max_keepalive,
            max_connections=max_connections,
        ),
        verify=ssl_ctx,
        trust_env=True,
    )


def create_sync_client(
    *,
    verify: bool = True,
    timeout: float = 120.0,
    connect_timeout: float = 30.0,
    read_timeout: float | None = None,
    write_timeout: float | None = None,
    max_keepalive: int = 5,
    max_connections: int = 10,
) -> httpx.Client:
    """创建同步 httpx Client（云端 Provider 用）。

    ``timeout`` 是整体请求超时（回退值，当 read/write 未单独指定时使用）。
    ``read_timeout`` 独立控制读超时（生图等长响应场景）。
    ``write_timeout`` 独立控制写超时（请求体通常很小，可设短值）。
    ``connect_timeout`` 是 TCP+TLS 握手预算。
    """
    ssl_ctx = _build_ssl_context(verify)
    return httpx.Client(
        timeout=httpx.Timeout(
            connect=connect_timeout,
            read=read_timeout if read_timeout is not None else timeout,
            write=write_timeout if write_timeout is not None else timeout,
            pool=connect_timeout,
        ),
        limits=httpx.Limits(
            max_keepalive_connections=max_keepalive,
            max_connections=max_connections,
        ),
        verify=ssl_ctx,
        trust_env=True,
    )
