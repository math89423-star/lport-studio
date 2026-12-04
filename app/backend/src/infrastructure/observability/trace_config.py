"""追踪配置

根据环境变量配置 OpenTelemetry 追踪行为。
"""
import os
from typing import Optional


class TraceConfig:
    """追踪配置"""

    @staticmethod
    def is_enabled() -> bool:
        """是否启用追踪"""
        return os.environ.get('OTEL_ENABLED', 'true').lower() == 'true'

    @staticmethod
    def get_service_name() -> str:
        """获取服务名称"""
        return os.environ.get('OTEL_SERVICE_NAME', 'l-port-comfy-backend')

    @staticmethod
    def get_exporter_type() -> str:
        """获取导出器类型

        Returns:
            'none' - 不导出 span（默认，避免刷屏）
            'console' - 输出到控制台
            'otlp' - 导出到 OTLP 端点（生产环境）
        """
        return os.environ.get('OTEL_EXPORTER_TYPE', 'none')

    @staticmethod
    def instrument_sqlalchemy() -> bool:
        """是否自动追踪 SQLAlchemy 查询

        默认关闭：每条 SQL 都会生成一条 span，配合 console 导出器会严重刷屏。
        定位 N+1/慢查询时设 OTEL_INSTRUMENT_SQL=true 临时开启。
        """
        return os.environ.get('OTEL_INSTRUMENT_SQL', 'false').lower() == 'true'

    @staticmethod
    def get_otlp_endpoint() -> Optional[str]:
        """获取 OTLP 端点地址

        例如: http://localhost:4317 (Jaeger)
        """
        return os.environ.get('OTEL_EXPORTER_OTLP_ENDPOINT')

    @staticmethod
    def get_sample_rate() -> float:
        """获取采样率 (0.0 - 1.0)

        1.0 = 100% 采样（开发环境）
        0.1 = 10% 采样（生产环境）
        """
        return float(os.environ.get('OTEL_SAMPLE_RATE', '1.0'))

    @staticmethod
    def get_environment() -> str:
        """获取环境名称"""
        return os.environ.get('ENVIRONMENT', 'development')
