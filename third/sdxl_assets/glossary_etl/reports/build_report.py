"""
build_report.py — ETL 构建报告生成器

输出:
  - 构建统计 (各步骤耗时/数量)
  - 质量指标 (自动通过率/修复准确率)
  - 风险摘要 (实体误入/安全缺口/fallback 翻译)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional


@dataclass
class BuildMetrics:
    """单次构建的指标"""
    timestamp: str = ""
    # 数据量
    total_tags_fetched: int = 0
    total_canonical_resolved: int = 0
    total_deprecated_found: int = 0
    total_implications_walked: int = 0
    total_taxonomy_mapped: int = 0
    total_safety_routed: int = 0
    total_candidates_generated: int = 0

    # 对账
    total_compared: int = 0
    s0_auto_pass: int = 0
    s1_auto_fix: int = 0
    s2_review_translation: int = 0
    s3_review_taxonomy: int = 0
    s4_entity_or_drop: int = 0

    # 质量
    auto_pass_pct: float = 0.0
    deprecated_fix_accuracy: float = 0.0
    entity_misroute_count: int = 0
    explicit_safety_gap_count: int = 0
    fallback_translation_count: int = 0


@dataclass
class BuildReport:
    """完整构建报告"""
    build_id: str = ""
    started_at: str = ""
    finished_at: str = ""
    metrics: BuildMetrics = field(default_factory=BuildMetrics)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    red_line_violations: list[str] = field(default_factory=list)


class BuildReportWriter:
    """构建报告写入器"""

    def __init__(self, output_dir: Path):
        self._dir = Path(output_dir)
        self._dir.mkdir(parents=True, exist_ok=True)

    def write(self, report: BuildReport) -> Path:
        """写入构建报告 JSON"""
        path = self._dir / f"build_report_{report.build_id}.json"
        data = {
            "build_id": report.build_id,
            "started_at": report.started_at,
            "finished_at": report.finished_at,
            "metrics": vars(report.metrics),
            "warnings": report.warnings,
            "errors": report.errors,
            "red_line_violations": report.red_line_violations,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return path

    def write_markdown_summary(self, report: BuildReport) -> Path:
        """写入人类可读的 Markdown 摘要"""
        path = self._dir / f"build_summary_{report.build_id}.md"
        m = report.metrics

        lines = [
            f"# ETL Build Report — {report.build_id}",
            f"",
            f"**Started**: {report.started_at}",
            f"**Finished**: {report.finished_at}",
            f"",
            f"## Data Metrics",
            f"| Step | Count |",
            f"|---|---|",
            f"| Tags fetched | {m.total_tags_fetched:,} |",
            f"| Canonical resolved | {m.total_canonical_resolved:,} |",
            f"| Deprecated found | {m.total_deprecated_found:,} |",
            f"| Implications walked | {m.total_implications_walked:,} |",
            f"| Taxonomy mapped | {m.total_taxonomy_mapped:,} |",
            f"| Safety routed | {m.total_safety_routed:,} |",
            f"",
            f"## Reconciliation",
            f"| Queue | Count | Pct |",
            f"|---|---|---|",
            f"| S0 Auto Pass | {m.s0_auto_pass:,} | {m.auto_pass_pct:.1f}% |",
            f"| S1 Auto Fix | {m.s1_auto_fix:,} | — |",
            f"| S2 Review Translation | {m.s2_review_translation:,} | — |",
            f"| S3 Review Taxonomy | {m.s3_review_taxonomy:,} | — |",
            f"| S4 Entity/Drop | {m.s4_entity_or_drop:,} | — |",
            f"| **Total** | {m.total_compared:,} | 100% |",
            f"",
            f"## Quality Checks",
            f"| Metric | Value | Threshold | Pass |",
            f"|---|---|---|---|",
            f"| Auto pass precision | {m.auto_pass_pct:.1f}% | >= 98% | {'PASS' if m.auto_pass_pct >= 98 else 'FAIL'} |",
            f"| Deprecated fix accuracy | {m.deprecated_fix_accuracy:.1f}% | >= 99% | {'PASS' if m.deprecated_fix_accuracy >= 99 else 'FAIL'} |",
            f"| Entity misroute | {m.entity_misroute_count} | = 0 | {'PASS' if m.entity_misroute_count == 0 else 'FAIL'} |",
            f"| Explicit safety gap | {m.explicit_safety_gap_count} | = 0 | {'PASS' if m.explicit_safety_gap_count == 0 else 'FAIL'} |",
            f"| Fallback translation | {m.fallback_translation_count} | = 0 auto-curated | WARN |",
        ]

        if report.warnings:
            lines.append("")
            lines.append("## Warnings")
            for w in report.warnings:
                lines.append(f"- {w}")

        if report.errors:
            lines.append("")
            lines.append("## Errors")
            for e in report.errors:
                lines.append(f"- {e}")

        if report.red_line_violations:
            lines.append("")
            lines.append("## RED LINE VIOLATIONS")
            for v in report.red_line_violations:
                lines.append(f"- **{v}**")

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return path
