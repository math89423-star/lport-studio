"""Steward 长期记忆：SQLite 只读视图与 API 错误映射回归。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.core.config import Config
from src.services.steward.memory_service import StewardMemoryError, StewardMemoryService

SCHEMA = """
CREATE TABLE memories (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    text              TEXT    NOT NULL,
    tags              TEXT    NOT NULL DEFAULT '',
    scope             TEXT    NOT NULL DEFAULT '',
    pinned            INTEGER NOT NULL DEFAULT 0,
    created_at        INTEGER NOT NULL,
    updated_at        INTEGER NOT NULL,
    last_confirmed_at INTEGER NOT NULL,
    revision          INTEGER NOT NULL DEFAULT 1
)
"""


@pytest.fixture
def memory_home(tmp_path, monkeypatch):
    dsh_home = tmp_path / 'dsh'
    profile = dsh_home / 'profiles' / 'lport'
    cli = profile / 'node_modules' / '.bin' / 'dsh-ltm'
    db = dsh_home / 'memory' / 'ltm.db'
    cli.parent.mkdir(parents=True)
    cli.write_text('#!/bin/sh\n', encoding='utf-8')
    cli.chmod(0o755)
    db.parent.mkdir(parents=True)
    conn = sqlite3.connect(db)
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()

    monkeypatch.setattr(Config, 'STEWARD_DSH_HOME', str(dsh_home))
    monkeypatch.setattr(Config, 'STEWARD_DSH_PROFILE', 'lport')
    return dsh_home, db


def test_memory_list_reads_sqlite_without_writing(memory_home):
    _, db = memory_home
    conn = sqlite3.connect(db)
    conn.execute(
        'INSERT INTO memories (text, tags, scope, pinned, created_at, updated_at, '
        'last_confirmed_at, revision) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        ('【验收】只读列表', '验收 memory', '', 1, 1, 2, 2, 3),
    )
    conn.commit()
    conn.close()

    data = StewardMemoryService.list(limit=200)
    assert data['enabled'] is True
    assert data['db_exists'] is True
    assert data['count'] == 1
    assert data['pinned_count'] == 1
    assert data['records'][0]['text'] == '【验收】只读列表'
    assert data['records'][0]['revision'] == 3


def test_memory_list_handles_empty_db(memory_home):
    data = StewardMemoryService.list()
    assert data['count'] == 0
    assert data['records'] == []


def test_memory_route_maps_revision_conflict(app, monkeypatch):
    def conflict(_memory_id, _body):
        raise StewardMemoryError('记忆已被 Agent 更新，请刷新后再改', 'memory_conflict', 409, 7)

    monkeypatch.setattr(StewardMemoryService, 'update', staticmethod(conflict))
    client = app.test_client()
    response = client.patch('/api/steward/memory/42', json={'pinned': True})
    assert response.status_code == 409
    payload = response.get_json()
    assert payload['code'] == 'memory_conflict'
    assert payload['current_revision'] == 7


def test_memory_route_lists_data(app, memory_home):
    client = app.test_client()
    response = client.get('/api/steward/memory?limit=200')
    assert response.status_code == 200
    payload = response.get_json()['data']
    assert payload['enabled'] is True
    assert payload['records'] == []
