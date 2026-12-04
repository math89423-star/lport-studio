"""迁移/维护脚本统一使用的 SQLite 数据库路径解析工具。

权威路径与运行时 Flask 的 `app.instance_path` 保持一致：
- desktop:  app/backend/instance/lport_desktop.db
- server:   app/backend/instance/lport_cluster.db

优先级：
1. 显式环境变量 DESKTOP_DATABASE_URL / TOC_DATABASE_URL（desktop）
   或 SERVER_DATABASE_URL / TOB_DATABASE_URL（server）
2. 默认 instance/lport_desktop.db

所有迁移脚本 / 维护脚本必须通过本模块读取路径，不得再硬编码。
"""
from __future__ import annotations

import os
from pathlib import Path

# app/backend/  （本文件 app/backend/migrations/_db_path.py 的上级）
BACKEND_DIR = Path(__file__).resolve().parent.parent
INSTANCE_DIR = BACKEND_DIR / 'instance'

DESKTOP_DB_NAME = 'lport_desktop.db'
SERVER_DB_NAME = 'lport_cluster.db'


def _uri_to_path(uri: str) -> Path | None:
    """从 sqlite:/// URI 抽出绝对路径；非 sqlite URI 返回 None。"""
    if not uri.startswith('sqlite:///'):
        return None
    raw = uri[len('sqlite:///'):]
    p = Path(raw)
    if not p.is_absolute():
        # Flask 对相对 sqlite URI 默认解析到 app.instance_path
        p = INSTANCE_DIR / p
    return p


def resolve_db_path(mode: str | None = None) -> Path:
    """返回当前部署模式对应的 SQLite 数据库绝对路径。

    mode: 'desktop' 或 'server'；None 时读环境变量 DEPLOYMENT_MODE / APP_MODE。
    """
    if mode is None:
        mode = (
            os.getenv('DEPLOYMENT_MODE')
            or os.getenv('APP_MODE', 'desktop')
        ).lower()
        if mode == 'toc':
            mode = 'desktop'
        elif mode == 'tob':
            mode = 'server'

    if mode == 'server':
        uri = os.getenv('SERVER_DATABASE_URL') or os.getenv('TOB_DATABASE_URL')
        default = INSTANCE_DIR / SERVER_DB_NAME
    else:
        uri = os.getenv('DESKTOP_DATABASE_URL') or os.getenv('TOC_DATABASE_URL')
        default = INSTANCE_DIR / DESKTOP_DB_NAME

    if uri:
        path = _uri_to_path(uri)
        if path is not None:
            return path

    return default


def desktop_db_path() -> Path:
    """直接拿 desktop 版数据库路径（迁移脚本最常用）。"""
    return resolve_db_path('desktop')
