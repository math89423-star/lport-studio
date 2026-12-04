"""可观测性基础设施

提供分布式追踪、指标收集等可观测性能力。
"""
from .tracer_provider import init_tracer, get_tracer, TRACING_ENABLED
from .span_decorator import trace_span

__all__ = ['init_tracer', 'get_tracer', 'trace_span', 'TRACING_ENABLED']
