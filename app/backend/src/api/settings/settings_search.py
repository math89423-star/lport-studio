"""搜索代理设置 API — 前端开关控制。

字段语义:
  - search_proxy_enabled: 控制使用 SearXNG(True) 还是 DDG 直连(False)
  - search_proxy_url: SearXNG 上游代理地址。保存时同步写入公共 infra 的
    settings.yml（SearXNG 为服务器级公共设施，归属外部基础设施，
    本项目不持有容器与配置文件；路径由 LPORT_SEARXNG_SETTINGS 指定)。
    web_search.py 不直接消费此字段。
"""
import os
import subprocess

import yaml
from flask import Blueprint, request, jsonify, Response
from src.services.system_setting_service import SystemSettingService
from src.utils.logger import global_logger

settings_search_bp = Blueprint('settings_search', __name__)

_SEARXNG_SETTINGS = os.environ.get("LPORT_SEARXNG_SETTINGS", "")
_SEARXNG_CONTAINER = "searxng"

DEFAULTS = {
    "search_proxy_enabled": "false",
    "search_proxy_url": "",
}


def _get_setting(key: str) -> str:
    """读取单个设置，不存在返回默认值。"""
    value = SystemSettingService.get_value(key)
    if value is not None:
        return value
    return DEFAULTS.get(key, "")


def _set_setting(key: str, value: str) -> None:
    """写入或更新单个设置。"""
    SystemSettingService.set_value(key, value)


def _update_searxng_proxy(proxy_url: str) -> bool:
    """将代理地址写入 SearXNG 的 settings.yml 并重启容器。

    只有 settings.yml 存在且包含 outgoing.proxies 节点时才操作，
    避免在容器未部署时破坏配置文件。
    """
    if not _SEARXNG_SETTINGS:
        global_logger.info("[SearchProxy] 未配置 LPORT_SEARXNG_SETTINGS，跳过写盘")
        return False

    if not os.path.exists(_SEARXNG_SETTINGS):
        global_logger.warning(f"[SearchProxy] SearXNG 配置文件不存在: {_SEARXNG_SETTINGS}")
        return False

    try:
        with open(_SEARXNG_SETTINGS, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)

        if not isinstance(cfg, dict):
            global_logger.error("[SearchProxy] settings.yml 解析结果异常")
            return False

        # 确保 outgoing.proxies 节点存在
        cfg.setdefault("outgoing", {})
        cfg["outgoing"].setdefault("proxies", {})
        cfg["outgoing"]["proxies"]["all://"] = [proxy_url]

        with open(_SEARXNG_SETTINGS, "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

        global_logger.info(f"[SearchProxy] settings.yml 已更新代理: {proxy_url}")
    except Exception as e:
        global_logger.error(f"[SearchProxy] 更新 settings.yml 失败: {e}")
        return False

    # 重启公共 infra 的 searxng 容器
    try:
        result = subprocess.run(
            ["docker", "restart", _SEARXNG_CONTAINER],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0:
            global_logger.info("[SearchProxy] SearXNG 容器已重启")
            return True
        else:
            global_logger.error(f"[SearchProxy] 容器重启失败: {result.stderr}")
            return False
    except Exception as e:
        global_logger.error(f"[SearchProxy] 容器重启异常: {e}")
        return False


@settings_search_bp.route('/', strict_slashes=False, methods=['GET'])
def get_search_proxy() -> tuple[Response, int]:
    """获取搜索代理配置。"""
    return jsonify({
        "data": {
            "search_proxy_enabled": _get_setting("search_proxy_enabled"),
            "search_proxy_url": _get_setting("search_proxy_url"),
        }
    }), 200


@settings_search_bp.route('/', strict_slashes=False, methods=['POST'])
def update_search_proxy() -> tuple[Response, int]:
    """更新搜索代理配置。search_proxy_url 变更时同步更新 SearXNG 容器配置。"""
    data = request.json or {}

    if "search_proxy_enabled" in data:
        _set_setting("search_proxy_enabled", str(data["search_proxy_enabled"]).lower())

    proxy_updated = False
    if "search_proxy_url" in data:
        new_url = str(data["search_proxy_url"]).strip()
        if new_url:
            _set_setting("search_proxy_url", new_url)
            proxy_updated = _update_searxng_proxy(new_url)

    return jsonify({
        "message": "ok",
        "proxy_restarted": proxy_updated,
    }), 200
