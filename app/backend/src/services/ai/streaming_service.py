# backend/app/services/ai/streaming_service.py
"""SSE 流式服务 — 工具边界事件 + token 级流式

Step 1 (本次): 工具边界事件 (tool_start / tool_end / tool_error / section / done / error)
Step 2 (后续): 全令牌级流式 (on_chunk 在 _stream_and_collect 中逐 token 推送)

使用模式:
    callback = StreamCallback()
    threading.Thread(target=_run_chat, args=(callback,)).start()

    for event in callback.iter_events():
        yield format_sse(event)  # Flask SSE Response generator
"""

from __future__ import annotations

import json
import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, Generator


# ── 事件类型常量 ──

class StreamEventType:
    TOOL_START = "tool_start"   # 工具开始执行
    TOOL_END = "tool_end"       # 工具执行成功
    TOOL_ERROR = "tool_error"   # 工具执行失败
    SECTION = "section"         # 阶段切换 (如 "正在思考...")
    PROGRESS = "progress"       # 步骤进度 {done, total}（确定性链路，如 /draw 硬触发）
    ARTIFACT = "artifact"       # 工具产物卡（Steward 体检/盘点/诊断）
    APPROVAL = "approval"       # 审批卡（Steward 写操作）
    CHUNK = "chunk"             # token 级文本块 (Step 2)
    DONE = "done"               # 对话完成, 含完整结果
    ERROR = "error"             # 对话失败
    CANCELLED = "cancelled"     # 当前轮被主动取消（不是失败）


# ── 事件数据结构 ──

@dataclass
class StreamEvent:
    """流式事件 — 类型 + 携带数据"""
    type: str
    data: Dict[str, Any] = field(default_factory=dict)


# ── 回调协议 ──

class StreamCallback:
    """流式回调 — chat_service / llm_service 在各关键节点调用。

    线程安全: put() 可在任意线程调用, iter_events() 在调用线程消费。
    _sentinel 标记流结束, 生成器收到后停止迭代。

    Heartbeat: 后台线程每 15s 发 SSE comment (: heartbeat), 防止网关
    (Nginx proxy_read_timeout 默认 60s) 在长 LLM 调用期间掐断连接。
    """

    _sentinel = object()
    _HEARTBEAT_INTERVAL = 7  # 秒 (必须 < 前端 visibility 检测阈值的一半, 当前前端阈值 20s)

    def __init__(self):
        self._queue: queue.Queue = queue.Queue()
        self._done = False
        self._cancel_event = threading.Event()
        self._heartbeat_started = False
        self._lock = threading.Lock()

    @property
    def cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def cancel(self, *, notify: bool = False) -> None:
        """标记客户端已断开；后台任务据此终止外部进程。

        notify=True 时先补一个 cancelled 事件，让仍在线的前端把“用户主动
        打断”与“连接异常断开”区分开；客户端已断开的路径不需要通知。
        """
        with self._lock:
            if self._done:
                return
            if notify:
                self._queue.put(StreamEvent(type=StreamEventType.CANCELLED, data={}))
            self._cancel_event.set()
            self._close()

    # ── 内部方法 ──

    def _start_heartbeat(self):
        """启动后台心跳线程 (仅首次 put 时触发一次)"""
        with self._lock:
            if self._heartbeat_started:
                return
            self._heartbeat_started = True

        def _beat():
            while not self._done:
                # 每 0.5s 检查 _done, 每 HEARTBEAT_INTERVAL 发一次心跳
                for _ in range(self._HEARTBEAT_INTERVAL * 2):
                    if self._done:
                        return
                    time.sleep(0.5)
                if self._done:
                    return
                try:
                    self._queue.put(StreamEvent(type="heartbeat", data={}))
                except Exception:
                    pass

        t = threading.Thread(target=_beat, daemon=True)
        t.start()

    def _put(self, event: StreamEvent):
        """放入事件队列 (线程安全), 首次调用自动启心跳"""
        if not self._done and not self.cancelled:
            self._start_heartbeat()
            self._queue.put(event)

    def _close(self):
        """发送流结束信号"""
        if not self._done:
            self._done = True
            self._queue.put(self._sentinel)

    def get(self, timeout: Optional[float] = None) -> Optional[StreamEvent]:
        """阻塞获取下一个事件，返回 None 表示流已结束 (仅用于测试/调试)。"""
        try:
            item = self._queue.get(timeout=timeout)
        except queue.Empty:
            return None
        if item is self._sentinel:
            return None
        return item

    def iter_events(
        self,
        *,
        idle_timeout: Optional[float] = None,
        on_idle: Optional[Any] = None,
    ) -> Generator[StreamEvent, None, None]:
        """迭代所有事件；传 idle_timeout 时定期调用 on_idle 检查客户端连接。

        on_idle 返回 True 表示客户端已断开，此时取消后台任务并结束生成器。
        """
        while True:
            if idle_timeout is None:
                item = self._queue.get()
            else:
                try:
                    item = self._queue.get(timeout=idle_timeout)
                except queue.Empty:
                    if on_idle is not None and on_idle():
                        self.cancel()
                        return
                    continue
            if item is self._sentinel:
                return
            yield item

    # ── 回调方法 (调用方接口) ──

    def on_tool_start(self, tool_name: str, tool_args: Dict[str, Any]):
        """工具开始执行"""
        self._put(StreamEvent(
            type=StreamEventType.TOOL_START,
            data={"tool": tool_name, "args": tool_args},
        ))

    def on_tool_end(self, tool_name: str, result_preview: str = ""):
        """工具执行成功"""
        self._put(StreamEvent(
            type=StreamEventType.TOOL_END,
            data={
                "tool": tool_name,
                "result_preview": result_preview[:200],
            },
        ))

    def on_tool_error(self, tool_name: str, error: str):
        """工具执行失败"""
        self._put(StreamEvent(
            type=StreamEventType.TOOL_ERROR,
            data={"tool": tool_name, "error": error},
        ))

    def on_section(self, section: str):
        """阶段切换 — 前端可用此更新 LoadingIndicator"""
        self._put(StreamEvent(
            type=StreamEventType.SECTION,
            data={"section": section},
        ))

    def on_progress(self, done: int, total: int):
        """步骤进度 — 仅确定性链路使用（不知道总步数就别发）"""
        self._put(StreamEvent(
            type=StreamEventType.PROGRESS,
            data={"done": done, "total": total},
        ))

    def on_artifact(self, kind: str, title: str, summary: str = "", payload: Optional[Dict[str, Any]] = None):
        """工具产物卡 — Steward 的资源体检/模型清单/工作流诊断/队列快照。"""
        self._put(StreamEvent(
            type=StreamEventType.ARTIFACT,
            data={
                "kind": kind,
                "title": title,
                "summary": summary,
                "payload": payload or {},
            },
        ))

    def on_approval(self, approval: Dict[str, Any]):
        """审批卡 — Steward 写操作在 pending 时推给前端。"""
        self._put(StreamEvent(
            type=StreamEventType.APPROVAL,
            data={"approval": approval},
        ))

    def on_chunk(self, text: str):
        """token 级文本块 (Step 2 全令牌流式时使用)"""
        self._put(StreamEvent(
            type=StreamEventType.CHUNK,
            data={"text": text},
        ))

    def on_done(self, result: Dict[str, Any]):
        """对话成功完成 — 携带完整结果 (reply, session_id, token_usage 等)"""
        self._put(StreamEvent(
            type=StreamEventType.DONE,
            data=result,
        ))
        self._close()

    def on_error(self, error: str):
        """对话失败"""
        self._put(StreamEvent(
            type=StreamEventType.ERROR,
            data={"error": error},
        ))
        self._close()


# ── SSE 格式化 ──

def format_sse(event: StreamEvent) -> str:
    """将 StreamEvent 格式化为 SSE 文本行。

    SSE 协议: "data: <json>\n\n"
    每个事件一行 data, 空行分隔。
    heartbeat 事件输出为 SSE comment (": heartbeat\n\n"),
    浏览器/代理识别为 keep-alive, 前端 JS 忽略。
    """
    if event.type == "heartbeat":
        # 用合法 data 帧而非 SSE comment — 前端需更新 lastSseEventTs
        # 防止 visibilitychange 检测误判连接断开触发 recoverStream
        return "data: {\"type\":\"heartbeat\"}\n\n"
    payload = json.dumps(
        {"type": event.type, **event.data},
        ensure_ascii=False,
    )
    return f"data: {payload}\n\n"


# ── 便利: 后台运行 chat + 流式返回 SSE ──

def stream_chat(
    chat_fn,
    callback: StreamCallback,
    *args,
    **kwargs,
) -> Generator[str, None, None]:
    """在后台线程执行 chat_fn, 主线程流式返回 SSE 文本。

    Args:
        chat_fn: 对话函数, 签名为 fn(callback, *args, **kwargs)
        callback: StreamCallback 实例
        *args, **kwargs: 传递给 chat_fn 的额外参数

    Yields:
        SSE 格式的文本行

    用法 (Flask):
        def sse_endpoint():
            callback = StreamCallback()
            def _run():
                with app.app_context():
                    try:
                        ChatService.chat(
                            callback=callback, message="...", ...
                        )
                    except Exception as e:
                        callback.on_error(str(e))
            threading.Thread(target=_run, daemon=True).start()
            return Response(
                stream_chat(None, callback),
                mimetype='text/event-stream',
            )
    """
    def _runner():
        try:
            chat_fn(callback=callback, *args, **kwargs)
        except Exception as exc:
            callback.on_error(str(exc))

    thread = threading.Thread(target=_runner, daemon=True)
    thread.start()

    for event in callback.iter_events():
        yield format_sse(event)
