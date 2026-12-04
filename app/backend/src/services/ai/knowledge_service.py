# backend/app/services/ai/knowledge_service.py
from src.models.task_log import TaskLog
from src.core.extensions import db

from sqlalchemy import func

import json

class KnowledgeService:
    @staticmethod
    def build_knowledge_graph():
        """
        从历史任务中提纯模型效能与用户偏好，生成 LLM 可读的知识图谱
        """
        knowledge = {
            "model_performance": {},
            "tag_clusters": {}
        }
        
        # 1. 统计模型表现 (成功率、平均耗时、用户平均评分)
        models = db.session.query(
            TaskLog.base_model,
            func.count(TaskLog.id).label('total_uses'),
            func.avg(TaskLog.execution_time_ms).label('avg_time'),
            func.avg(TaskLog.user_rating).label('avg_rating')
        ).filter(TaskLog.base_model != None, TaskLog.status == 'completed').group_by(TaskLog.base_model).all()

        for m in models:
            if not m.base_model: continue
            knowledge["model_performance"][m.base_model] = {
                "total_uses": m.total_uses,
                "avg_time_ms": int(m.avg_time) if m.avg_time else 0,
                "user_satisfaction": round(m.avg_rating, 2) if m.avg_rating else 0.0
            }

        # 2. 统计崩溃率预警 (哪些模型最容易炸)
        failed_models = db.session.query(
            TaskLog.base_model,
            func.count(TaskLog.id).label('fail_count')
        ).filter(TaskLog.base_model != None, TaskLog.status == 'failed').group_by(TaskLog.base_model).all()

        for f in failed_models:
            if f.base_model in knowledge["model_performance"]:
                total = knowledge["model_performance"][f.base_model]["total_uses"] + f.fail_count
                knowledge["model_performance"][f.base_model]["fail_rate"] = f"{round((f.fail_count / total) * 100, 1)}%"

        # 3. 提取用户近期偏好的 AI Tags
        recent_tags = db.session.query(TaskLog.ai_tags).filter(
            TaskLog.ai_tags != None, TaskLog.user_rating > -1
        ).order_by(TaskLog.created_at.desc()).limit(100).all()

        tag_counts = {}
        for (tags_str,) in recent_tags:
            try:
                tags = json.loads(tags_str)
                for t in tags:
                    tag_counts[t] = tag_counts.get(t, 0) + 1
            except Exception: pass
            
        # 取 Top 10 常用词
        knowledge["tag_clusters"]["favorite_styles"] = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)[:10]

        return knowledge