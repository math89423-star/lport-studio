"""Trace Context 传播工具

用于在跨进程、跨服务调用中传播 trace context。
"""
from typing import Dict, Optional
from opentelemetry import trace
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator


def inject_trace_context(carrier: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """将当前 trace context 注入到 carrier 中

    用于跨进程传播（例如：Celery 任务、HTTP 请求）

    Args:
        carrier: 用于携带 trace context 的字典（如 HTTP headers）

    Returns:
        注入了 trace context 的 carrier
    """
    if carrier is None:
        carrier = {}

    propagator = TraceContextTextMapPropagator()
    propagator.inject(carrier)

    return carrier


def extract_trace_context(carrier: Dict[str, str]) -> trace.Context:
    """从 carrier 中提取 trace context

    用于接收跨进程传播的 trace context

    Args:
        carrier: 携带 trace context 的字典（如 HTTP headers）

    Returns:
        提取的 trace context
    """
    propagator = TraceContextTextMapPropagator()
    return propagator.extract(carrier)


def get_current_trace_id() -> Optional[str]:
    """获取当前 trace ID

    Returns:
        当前 trace ID（16 进制字符串），如果没有活跃 span 则返回 None
    """
    span = trace.get_current_span()
    if span and span.get_span_context().is_valid:
        return format(span.get_span_context().trace_id, '032x')
    return None


def get_current_span_id() -> Optional[str]:
    """获取当前 span ID

    Returns:
        当前 span ID（16 进制字符串），如果没有活跃 span 则返回 None
    """
    span = trace.get_current_span()
    if span and span.get_span_context().is_valid:
        return format(span.get_span_context().span_id, '016x')
    return None
