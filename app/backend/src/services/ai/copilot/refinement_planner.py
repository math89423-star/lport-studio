# backend/app/services/ai/copilot/refinement_planner.py
"""
RefinementPlanner - 精修规划器

职责:
- 基于 intent 生成精修建议
- v1 只生成建议，不执行
"""

from typing import Dict, Any, List


class RefinementPlanner:
    """精修规划器 - 阶段 3 骨架版本（返回 mock 数据）"""

    @classmethod
    def plan(
        cls,
        intent: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        生成精修建议

        Args:
            intent: StructuredIntent

        Returns:
            精修建议列表
        """
        # Mock 精修建议
        suggestions = [
            {
                "stage_name": "face_detail_pass",
                "reason": "Enhance facial details for character focus",
                "template_id": "face_detailer",
                "params": {}
            }
        ]

        return suggestions
