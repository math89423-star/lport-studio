"""
negative_memory.py — 负向记忆 (Negative Memory)

职责:
  - 记录用户拒绝/移除的标签 (negative feedback)
  - 在后续同 session 检索中降权这些标签
  - 不跨 session 持久化 (session-scoped)

不自动改写检索结果 — 仅降权，不硬删除。
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Optional


class NegativeMemory:
    """Session-scoped negative memory。

    记录用户拒绝的标签 + 拒绝原因，后续检索中降权。
    LRU 淘汰，最大记忆上限 500。
    """

    MAX_MEMORY = 500

    def __init__(self):
        self._rejected: OrderedDict[str, float] = OrderedDict()  # en → penalty weight
        self._rejection_reasons: dict[str, str] = {}              # en → reason

    def reject(self, en: str, reason: str = "", penalty: float = 0.5):
        """记录拒绝一个标签。

        Args:
            en: tag 英文名
            reason: 拒绝原因 (可选)
            penalty: 降权系数 (0~1, 越大降权越强)
        """
        self._rejected[en] = penalty
        if reason:
            self._rejection_reasons[en] = reason
        # LRU eviction
        while len(self._rejected) > self.MAX_MEMORY:
            self._rejected.popitem(last=False)

    def is_rejected(self, en: str) -> bool:
        """检查标签是否已被拒绝"""
        return en in self._rejected

    def get_penalty(self, en: str) -> float:
        """获取标签的降权系数"""
        return self._rejected.get(en, 0.0)

    def apply_penalty(self, items: list[dict], field: str = "final_score") -> list[dict]:
        """对候选列表应用降权。

        对每个被拒绝的标签: score *= (1 - penalty)
        """
        for item in items:
            en = item.get("en", "")
            penalty = self._rejected.get(en, 0.0)
            if penalty > 0 and field in item:
                item[field] = item[field] * (1.0 - penalty)
        return items

    def clear(self):
        """清除所有记忆"""
        self._rejected.clear()
        self._rejection_reasons.clear()

    @property
    def size(self) -> int:
        return len(self._rejected)

    def get_rejected_tags(self) -> list[str]:
        """返回已拒绝标签列表"""
        return list(self._rejected.keys())
