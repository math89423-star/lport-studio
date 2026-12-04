"""Span 装饰器

提供便捷的装饰器，用于自动创建和管理 span。
"""
import functools
from typing import Callable, Optional, Dict, Any

from .tracer_provider import get_tracer, TRACING_ENABLED

# 尝试导入 OpenTelemetry，如果未安装则使用 NoOp
try:
    from opentelemetry import trace
    from opentelemetry.trace import Status, StatusCode
except ImportError:
    trace = None
    Status = None
    StatusCode = None


def trace_span(
    name: Optional[str] = None,
    tracer_name: Optional[str] = None,
    attributes: Optional[Dict[str, Any]] = None,
    record_exception: bool = True
):
    """装饰器：自动为函数创建 span

    Args:
        name: Span 名称，默认使用 "module.function"
        tracer_name: Tracer 名称，默认使用函数所在模块名
        attributes: 要添加到 span 的属性
        record_exception: 是否记录异常到 span

    Example:
        @trace_span(attributes={"task.type": "image_generation"})
        def create_task(task_dto):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # 如果追踪未启用，直接执行函数
            if not TRACING_ENABLED:
                return func(*args, **kwargs)

            # 确定 tracer 名称
            _tracer_name = tracer_name or func.__module__
            tracer = get_tracer(_tracer_name)

            # 确定 span 名称
            _span_name = name or f"{func.__module__}.{func.__name__}"

            # 创建 span
            with tracer.start_as_current_span(_span_name) as span:
                # 添加自定义属性
                if attributes:
                    for key, value in attributes.items():
                        span.set_attribute(key, value)

                # 添加函数参数作为属性（仅记录简单类型）
                for i, arg in enumerate(args):
                    if isinstance(arg, (str, int, float, bool)):
                        span.set_attribute(f"arg.{i}", arg)

                for key, value in kwargs.items():
                    if isinstance(value, (str, int, float, bool)):
                        span.set_attribute(f"kwarg.{key}", value)

                try:
                    result = func(*args, **kwargs)
                    span.set_status(Status(StatusCode.OK))
                    return result
                except Exception as e:
                    if record_exception:
                        span.record_exception(e)
                    span.set_status(Status(StatusCode.ERROR, str(e)))
                    raise

        return wrapper
    return decorator


def trace_async_span(
    name: Optional[str] = None,
    tracer_name: Optional[str] = None,
    attributes: Optional[Dict[str, Any]] = None,
    record_exception: bool = True
):
    """装饰器：自动为异步函数创建 span

    Args:
        name: Span 名称，默认使用 "module.function"
        tracer_name: Tracer 名称，默认使用函数所在模块名
        attributes: 要添加到 span 的属性
        record_exception: 是否记录异常到 span

    Example:
        @trace_async_span(attributes={"task.type": "async_task"})
        async def execute_async_task(task_id):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            # 如果追踪未启用，直接执行函数
            if not TRACING_ENABLED:
                return await func(*args, **kwargs)

            # 确定 tracer 名称
            _tracer_name = tracer_name or func.__module__
            tracer = get_tracer(_tracer_name)

            # 确定 span 名称
            _span_name = name or f"{func.__module__}.{func.__name__}"

            # 创建 span
            with tracer.start_as_current_span(_span_name) as span:
                # 添加自定义属性
                if attributes:
                    for key, value in attributes.items():
                        span.set_attribute(key, value)

                # 添加函数参数作为属性（仅记录简单类型）
                for i, arg in enumerate(args):
                    if isinstance(arg, (str, int, float, bool)):
                        span.set_attribute(f"arg.{i}", arg)

                for key, value in kwargs.items():
                    if isinstance(value, (str, int, float, bool)):
                        span.set_attribute(f"kwarg.{key}", value)

                try:
                    result = await func(*args, **kwargs)
                    span.set_status(Status(StatusCode.OK))
                    return result
                except Exception as e:
                    if record_exception:
                        span.record_exception(e)
                    span.set_status(Status(StatusCode.ERROR, str(e)))
                    raise

        return wrapper
    return decorator
