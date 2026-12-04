"""TracerProvider 初始化

负责初始化 OpenTelemetry TracerProvider 和配置导出器。
"""
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# 尝试导入 OpenTelemetry，如果未安装则禁用追踪
try:
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
    from opentelemetry.sdk.resources import Resource, SERVICE_NAME, DEPLOYMENT_ENVIRONMENT
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.sampling import TraceIdRatioBased
    TRACING_ENABLED = True
except ImportError:
    logger.warning("OpenTelemetry not installed, distributed tracing disabled. "
                   "Install with: pip install opentelemetry-api opentelemetry-sdk opentelemetry-instrumentation-flask")
    TRACING_ENABLED = False
    trace = None
    TracerProvider = None
    BatchSpanProcessor = None
    ConsoleSpanExporter = None
    Resource = None
    SERVICE_NAME = None
    DEPLOYMENT_ENVIRONMENT = None
    OTLPSpanExporter = None
    TraceIdRatioBased = None

from .trace_config import TraceConfig

_tracer_provider: Optional[TracerProvider] = None


def init_tracer() -> None:
    """初始化全局 TracerProvider

    根据配置选择不同的导出器：
    - console: 输出到控制台（开发环境）
    - otlp: 导出到 OTLP 端点（生产环境）
    """
    global _tracer_provider

    if not TRACING_ENABLED:
        logger.info("Tracing disabled (OpenTelemetry not installed)")
        return

    if not TraceConfig.is_enabled():
        return

    if _tracer_provider is not None:
        return

    # 创建资源（服务元数据）
    resource = Resource.create({
        SERVICE_NAME: TraceConfig.get_service_name(),
        DEPLOYMENT_ENVIRONMENT: TraceConfig.get_environment(),
    })

    # 创建 TracerProvider（带采样器）
    sampler = TraceIdRatioBased(TraceConfig.get_sample_rate())
    _tracer_provider = TracerProvider(resource=resource, sampler=sampler)

    # 配置导出器
    exporter_type = TraceConfig.get_exporter_type()

    if exporter_type == 'otlp':
        otlp_endpoint = TraceConfig.get_otlp_endpoint()
        if otlp_endpoint:
            exporter = OTLPSpanExporter(endpoint=otlp_endpoint, insecure=True)
            _tracer_provider.add_span_processor(BatchSpanProcessor(exporter))
        else:
            logger.warning("OTEL_EXPORTER_TYPE=otlp 但未设置 OTEL_EXPORTER_OTLP_ENDPOINT，span 将被丢弃")
    elif exporter_type == 'console':
        exporter = ConsoleSpanExporter()
        _tracer_provider.add_span_processor(BatchSpanProcessor(exporter))
    # 'none' 或其它值：不挂 span processor，span 创建后直接丢弃，不污染控制台

    # 设置全局 TracerProvider
    trace.set_tracer_provider(_tracer_provider)


def get_tracer(name: str):
    """获取 Tracer 实例

    Args:
        name: Tracer 名称，通常使用模块名（如 'application.task'）

    Returns:
        Tracer 实例，如果追踪未启用则返回 NoOp Tracer
    """
    if not TRACING_ENABLED:
        # 返回一个 NoOp tracer（什么都不做）
        return NoOpTracer()

    if _tracer_provider is None:
        init_tracer()

    return trace.get_tracer(name)


class NoOpTracer:
    """NoOp Tracer，当 OpenTelemetry 未安装时使用"""
    def start_span(self, *args, **kwargs):
        return NoOpSpan()

    def start_as_current_span(self, *args, **kwargs):
        from contextlib import contextmanager
        @contextmanager
        def noop():
            yield NoOpSpan()
        return noop()


class NoOpSpan:
    """NoOp Span，什么都不做"""
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def set_attribute(self, *args, **kwargs):
        pass

    def set_status(self, *args, **kwargs):
        pass

    def record_exception(self, *args, **kwargs):
        pass
