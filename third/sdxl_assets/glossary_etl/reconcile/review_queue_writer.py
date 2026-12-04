"""
review_queue_writer.py — 审计队列写入器

职责:
  - 将对账分歧结果写入结构化文件 (JSONL)
  - 每条分歧绑定完整证据链
  - 不输出"建议修"无证据的条目

输出格式: 每行一条 ReconcileItem JSON
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from sdxl_assets.glossary_etl.reconcile.diff_engine import ReconcileItem, ReconcileReport


@dataclass
class ReviewQueueStats:
    """审计队列统计"""
    total_items: int = 0
    by_queue: dict = field(default_factory=dict)
    by_priority: dict = field(default_factory=dict)
    by_issue_type: dict = field(default_factory=dict)
    by_action: dict = field(default_factory=dict)
    generated_at: str = ""


class ReviewQueueWriter:
    """审计队列写入器。

    输出:
      - review_queue.jsonl: 全量分歧队列
      - review_queue_summary.json: 统计摘要
      - audit_pack/: 按队列/优先级拆分的审计文件夹
    """

    def __init__(self, output_dir: Path):
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

    def write(self, report: ReconcileReport) -> Path:
        """写入全量分歧队列。

        Returns:
            写入的 review_queue.jsonl 路径
        """
        timestamp = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%dT%H:%M:%S+08:00")

        # ── 1. 全量 JSONL ──
        jsonl_path = self._output_dir / "review_queue.jsonl"
        items_for_review = [item for item in report.items if item.queue != "S0_AUTO_PASS"]

        with open(jsonl_path, "w", encoding="utf-8") as f:
            for item in items_for_review:
                f.write(json.dumps(self._serialize_item(item), ensure_ascii=False) + "\n")

        # ── 2. 统计摘要 ──
        stats = self._build_stats(report, timestamp)
        summary_path = self._output_dir / "review_queue_summary.json"
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)

        # ── 3. 按优先级拆分 ──
        for priority in ["P0", "P1", "P2", "P3"]:
            priority_items = [i for i in items_for_review if i.priority == priority]
            if priority_items:
                p_dir = self._output_dir / "audit_pack" / priority
                p_dir.mkdir(parents=True, exist_ok=True)
                p_path = p_dir / "review_items.jsonl"
                with open(p_path, "w", encoding="utf-8") as f:
                    for item in priority_items:
                        f.write(json.dumps(self._serialize_item(item), ensure_ascii=False) + "\n")

        return jsonl_path

    def _serialize_item(self, item: ReconcileItem) -> dict:
        """将 ReconcileItem 序列化为审计友好格式"""
        return {
            "en": item.en,
            "issue_type": item.issue_type,
            "queue": item.queue,
            "priority": item.priority,
            "current_lport": item.current_lport,
            "reference_candidate": item.reference_candidate,
            "evidence": item.evidence,
            "recommended_action": item.recommended_action,
            "audit_required": item.audit_required,
            "risk_flags": item.evidence.get("risk_flags", []),
        }

    def _build_stats(self, report: ReconcileReport, timestamp: str) -> dict:
        """构建统计摘要"""
        by_queue = {}
        by_priority = {}
        by_issue_type = {}
        by_action = {}

        for item in report.items:
            by_queue[item.queue] = by_queue.get(item.queue, 0) + 1
            by_priority[item.priority] = by_priority.get(item.priority, 0) + 1
            if item.issue_type:
                by_issue_type[item.issue_type] = by_issue_type.get(item.issue_type, 0) + 1
            by_action[item.recommended_action] = by_action.get(item.recommended_action, 0) + 1

        return {
            "generated_at": timestamp,
            "totals": {
                "lport_entries": report.total_in_lport,
                "reference_entries": report.total_in_reference,
                "compared": report.total_compared,
            },
            "queue_distribution": {
                "S0_AUTO_PASS": by_queue.get("S0_AUTO_PASS", 0),
                "S1_AUTO_FIX_OBJECTIVE": by_queue.get("S1_AUTO_FIX_OBJECTIVE", 0),
                "S2_REVIEW_TRANSLATION_CONFLICT": by_queue.get("S2_REVIEW_TRANSLATION_CONFLICT", 0),
                "S3_REVIEW_TAXONOMY_CONFLICT": by_queue.get("S3_REVIEW_TAXONOMY_CONFLICT", 0),
                "S4_ENTITY_OR_DROP": by_queue.get("S4_ENTITY_OR_DROP", 0),
            },
            "priority_distribution": dict(sorted(by_priority.items())),
            "issue_type_distribution": dict(sorted(by_issue_type.items())),
            "action_distribution": dict(sorted(by_action.items())),
            "acceptance_criteria": {
                "S0_auto_pass_pct": round(by_queue.get("S0_AUTO_PASS", 0) / max(report.total_compared, 1) * 100, 2),
                "S1_objective_fix_pct": round(by_queue.get("S1_AUTO_FIX_OBJECTIVE", 0) / max(report.total_compared, 1) * 100, 2),
                "manual_review_pct": round(
                    (by_queue.get("S2_REVIEW_TRANSLATION_CONFLICT", 0) + by_queue.get("S3_REVIEW_TAXONOMY_CONFLICT", 0))
                    / max(report.total_compared, 1) * 100, 2,
                ),
            },
        }

    def get_items_for_review(self, report: ReconcileReport) -> list[ReconcileItem]:
        """返回所有需人工审核的条目 (非 S0)"""
        return [item for item in report.items if item.queue != "S0_AUTO_PASS"]

    def get_items_by_queue(self, report: ReconcileReport, queue: str) -> list[ReconcileItem]:
        """按队列筛选"""
        return [item for item in report.items if item.queue == queue]
