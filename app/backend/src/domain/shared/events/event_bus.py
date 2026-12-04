"""领域事件总线

简单的内存事件总线实现，用于发布和订阅领域事件。
"""
from typing import Dict, List, Callable, Any
from src.utils.logger import global_logger as logger


class EventBus:
    """事件总线（单例模式）"""

    _instance = None
    _handlers: Dict[str, List[Callable]] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._handlers = {}
        return cls._instance

    def subscribe(self, event_type: str, handler: Callable[[Any], None]) -> None:
        """订阅事件

        Args:
            event_type: 事件类型（类名）
            handler: 事件处理函数
        """
        if event_type not in self._handlers:
            self._handlers[event_type] = []

        self._handlers[event_type].append(handler)
        logger.debug(f"[EventBus] 订阅事件: {event_type}, handler={handler.__name__}")

    def publish(self, event: Any) -> None:
        """发布事件

        Args:
            event: 领域事件对象
        """
        event_type = event.__class__.__name__
        handlers = self._handlers.get(event_type, [])

        if not handlers:
            logger.debug(f"[EventBus] 无订阅者: {event_type}")
            return

        logger.info(f"📢 [EventBus] 发布事件: {event_type}, 订阅者数量={len(handlers)}")

        for handler in handlers:
            try:
                handler(event)
                logger.debug(f"[EventBus] 事件处理成功: {event_type} -> {handler.__name__}")
            except Exception as e:
                logger.error(f"❌ [EventBus] 事件处理失败: {event_type} -> {handler.__name__}, error={e}", exc_info=True)

    def clear(self) -> None:
        """清空所有订阅（主要用于测试）"""
        self._handlers.clear()
        logger.debug("[EventBus] 已清空所有订阅")


# 全局事件总线实例
event_bus = EventBus()
