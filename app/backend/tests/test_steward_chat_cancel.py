"""Steward 聊天取消：run 注册表与取消端点。"""

import threading
import time

from src.services.ai.streaming_service import StreamCallback
from src.services.steward.chat_run_registry import StewardChatRunRegistry
from src.services.steward.chat_service import StewardChatService


def test_registry_cancel_notifies_and_waits_for_finish():
    run_id = 'run_test_cancel_0001'
    callback = StreamCallback()
    assert StewardChatRunRegistry.register(run_id, 'sess-1', callback)

    def worker():
        deadline = time.time() + 2
        while not callback.cancelled and time.time() < deadline:
            time.sleep(0.005)
        StewardChatRunRegistry.finish(run_id)

    threading.Thread(target=worker, daemon=True).start()
    try:
        result = StewardChatRunRegistry.cancel(
            run_id, session_id='sess-1', wait_timeout=2,
        )
    finally:
        StewardChatRunRegistry.finish(run_id)

    assert result == {'run_id': run_id, 'status': 'cancelled', 'finished': True}
    assert [event.type for event in callback.iter_events()] == ['cancelled']


def test_registry_rejects_duplicate_active_run_and_allows_reuse_after_finish():
    run_id = 'run_test_duplicate_01'
    first = StreamCallback()
    second = StreamCallback()
    try:
        assert StewardChatRunRegistry.register(run_id, None, first)
        assert StewardChatRunRegistry.register(run_id, None, second) is False
        StewardChatRunRegistry.finish(run_id)
        assert StewardChatRunRegistry.register(run_id, None, second) is True
    finally:
        StewardChatRunRegistry.finish(run_id)


def test_registry_cancel_unknown_run_is_idempotent():
    result = StewardChatRunRegistry.cancel('run_test_missing_01')
    assert result == {
        'run_id': 'run_test_missing_01',
        'status': 'not_found',
        'finished': True,
    }


def test_registry_cancel_rejects_session_mismatch():
    run_id = 'run_test_mismatch_01'
    callback = StreamCallback()
    try:
        assert StewardChatRunRegistry.register(run_id, 'sess-a', callback)
        result = StewardChatRunRegistry.cancel(run_id, session_id='sess-b')
        assert result['status'] == 'not_found'
        assert callback.cancelled is False
    finally:
        StewardChatRunRegistry.finish(run_id)


def test_chat_stream_rejects_invalid_run_id(client):
    response = client.post(
        '/api/steward/chat/stream',
        json={'message': '测试', 'run_id': 'bad'},
    )
    assert response.status_code == 400
    assert StewardChatRunRegistry.active_count() == 0


def test_cancel_while_waiting_on_session_lock_skips_chat(app, monkeypatch):
    run_id = 'run_test_lock_wait_01'
    held_lock = threading.Lock()
    held_lock.acquire()
    lock_requested = threading.Event()
    chat_called = threading.Event()
    stream_result: dict[str, str] = {}

    def fake_chat(*, callback, message, session_id=None, attachment_ids=None):
        chat_called.set()

    monkeypatch.setattr(
        'src.api.steward._chat_lock',
        lambda key: (lock_requested.set() or held_lock),
    )
    monkeypatch.setattr(StewardChatService, 'chat', staticmethod(fake_chat))

    def run_stream():
        stream_client = app.test_client()
        response = stream_client.post(
            '/api/steward/chat/stream',
            json={'message': '排队取消', 'run_id': run_id},
            buffered=False,
        )
        stream_result['body'] = b''.join(response.response).decode('utf-8')

    stream_thread = threading.Thread(target=run_stream, daemon=True)
    stream_thread.start()
    assert lock_requested.wait(2), '对话线程没有进入会话锁等待'

    cancel_result: dict[str, object] = {}

    def run_cancel():
        cancel_client = app.test_client()
        response = cancel_client.post(
            '/api/steward/chat/cancel', json={'run_id': run_id},
        )
        cancel_result['payload'] = response.get_json()['data']

    cancel_thread = threading.Thread(target=run_cancel, daemon=True)
    cancel_thread.start()
    time.sleep(0.1)
    assert cancel_thread.is_alive(), '后台还占着锁时，取消接口不应提前返回'

    held_lock.release()
    cancel_thread.join(3)
    stream_thread.join(3)

    assert cancel_result['payload']['finished'] is True
    assert chat_called.is_set() is False, '排队中被取消的轮次不能启动对话'
    assert '"type": "cancelled"' in stream_result['body']
    assert StewardChatRunRegistry.active_count() == 0


def test_chat_cancel_endpoint_stops_stream_and_returns_only_after_exit(
    app, monkeypatch,
):
    run_id = 'run_test_api_cancel_01'
    entered = threading.Event()
    exited = threading.Event()

    def fake_chat(*, callback, message, session_id=None, attachment_ids=None):
        entered.set()
        deadline = time.time() + 3
        while not callback.cancelled and time.time() < deadline:
            time.sleep(0.005)
        exited.set()

    monkeypatch.setattr(StewardChatService, 'chat', staticmethod(fake_chat))

    stream_result: dict[str, str] = {}

    def run_stream():
        stream_client = app.test_client()
        response = stream_client.post(
            '/api/steward/chat/stream',
            json={'message': '测试取消', 'run_id': run_id},
            buffered=False,
        )
        stream_result['status'] = str(response.status_code)
        stream_result['body'] = b''.join(response.response).decode('utf-8')

    stream_thread = threading.Thread(target=run_stream, daemon=True)
    stream_thread.start()
    assert entered.wait(2), '后台对话线程没有启动'

    cancel_client = app.test_client()
    cancel_response = cancel_client.post(
        '/api/steward/chat/cancel', json={'run_id': run_id},
    )
    assert cancel_response.status_code == 200
    payload = cancel_response.get_json()['data']
    assert payload['status'] == 'cancelled'
    assert payload['finished'] is True
    assert exited.is_set(), '取消接口必须在后台线程退出后才返回'

    stream_thread.join(5)
    assert stream_result['status'] == '200'
    assert '"type": "cancelled"' in stream_result['body']
    assert StewardChatRunRegistry.active_count() == 0
