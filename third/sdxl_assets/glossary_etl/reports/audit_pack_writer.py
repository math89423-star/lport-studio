"""
audit_pack_writer.py — 审计送审包生成器

职责:
  - 生成对外送审的完整资料包
  - 包含: 分歧队列 + 证据链 + 统计数据 + 变更 diff
  - 遵循审计送审规范: 最小可复现能力

输出:
  audit_pack/
    README.md              — 包说明
    summary.json           — 统计摘要
    review_queue.jsonl     — 全量分歧队列
    P0/ P1/ P2/ P3/       — 按优先级拆分
    diff/                  — 变更 diff (L-Port modified vs original)
    evidence/              — 证据文件
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from sdxl_assets.glossary_etl.reconcile.diff_engine import ReconcileReport, ReconcileItem
from sdxl_assets.glossary_etl.reports.build_report import BuildReport


class AuditPackWriter:
    """审计送审包生成器"""

    def __init__(self, output_dir: Path):
        self._dir = Path(output_dir)
        self._dir.mkdir(parents=True, exist_ok=True)

    def write(
        self,
        report: ReconcileReport,
        build_report: Optional[BuildReport] = None,
        label: str = "",
    ) -> Path:
        """生成完整审计包。

        Returns:
            audit_pack 目录路径
        """
        timestamp = datetime.now(timezone(timedelta(hours=8))).strftime("%Y%m%d_%H%M%S")
        pack_dir = self._dir / f"audit_pack_{label}_{timestamp}" if label else self._dir / f"audit_pack_{timestamp}"
        pack_dir.mkdir(parents=True, exist_ok=True)

        # ── README ──
        self._write_readme(pack_dir, report, build_report, timestamp)

        # ── summary.json ──
        self._write_summary(pack_dir, report)

        # ── review items by priority ──
        items = [i for i in report.items if i.queue != "S0_AUTO_PASS"]
        for priority in ["P0", "P1", "P2", "P3"]:
            subset = [i for i in items if i.priority == priority]
            if subset:
                p_dir = pack_dir / priority
                p_dir.mkdir(exist_ok=True)
                self._write_review_jsonl(p_dir, subset)
                self._write_priority_readme(p_dir, priority, subset)

        # ── evidence dir ──
        evidence_dir = pack_dir / "evidence"
        evidence_dir.mkdir(exist_ok=True)
        self._write_evidence_summary(evidence_dir, items)

        # ── diff (if build_report available) ──
        if build_report:
            diff_dir = pack_dir / "diff"
            diff_dir.mkdir(exist_ok=True)
            self._write_diff_summary(diff_dir, build_report)

        print(f"[AuditPack] Written to {pack_dir}")
        return pack_dir

    def _write_readme(self, pack_dir: Path, report: ReconcileReport, build_report: Optional[BuildReport], timestamp: str):
        items = [i for i in report.items if i.queue != "S0_AUTO_PASS"]
        p0 = sum(1 for i in items if i.priority == "P0")
        p1 = sum(1 for i in items if i.priority == "P1")

        content = f"""# L-Port SDXL Glossary Audit Pack
**Generated**: {timestamp}
**Total compared**: {report.total_compared:,}
**Items for review**: {len(items):,}
**P0 (critical)**: {p0}
**P1 (high priority)**: {p1}

## Directory Structure
- `summary.json` — Statistical summary
- `P0/` — Critical items (safety / entity misroute / deprecated canonical)
- `P1/` — High priority (alias pollution / high post_count translation conflict)
- `P2/` — Category conflicts
- `P3/` — Low post_count zh_alias improvements
- `evidence/` — Evidence summary
- `diff/` — Build diff report

## Review Instructions
1. Start with P0 items — these may affect safety or entity routing.
2. Each item contains: en, current_lport, reference_candidate, evidence, recommended_action.
3. Use the evidence.danbooru_evidence to verify against Danbooru API.
4. Select one of: PASS current / ACCEPT candidate / EDIT manually / MOVE subcategory / EXACT-only / DROP / NEEDS WIKI / NEEDS LOCAL SDXL TEST.
"""
        with open(pack_dir / "README.md", "w", encoding="utf-8") as f:
            f.write(content)

    def _write_summary(self, pack_dir: Path, report: ReconcileReport):
        items = [i for i in report.items if i.queue != "S0_AUTO_PASS"]
        summary = {
            "total_compared": report.total_compared,
            "total_for_review": len(items),
            "queue_distribution": report.queue_counts,
            "by_priority": {},
            "by_issue_type": {},
            "by_action": {},
        }
        for item in items:
            summary["by_priority"][item.priority] = summary["by_priority"].get(item.priority, 0) + 1
            summary["by_issue_type"][item.issue_type] = summary["by_issue_type"].get(item.issue_type, 0) + 1
            summary["by_action"][item.recommended_action] = summary["by_action"].get(item.recommended_action, 0) + 1

        with open(pack_dir / "summary.json", "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)

    def _write_review_jsonl(self, dir: Path, items: list[ReconcileItem]):
        with open(dir / "review_items.jsonl", "w", encoding="utf-8") as f:
            for item in items:
                f.write(json.dumps({
                    "en": item.en,
                    "issue_type": item.issue_type,
                    "queue": item.queue,
                    "priority": item.priority,
                    "current_lport": item.current_lport,
                    "reference_candidate": item.reference_candidate,
                    "evidence": item.evidence,
                    "recommended_action": item.recommended_action,
                    "risk_flags": item.evidence.get("risk_flags", []),
                }, ensure_ascii=False) + "\n")

    def _write_priority_readme(self, dir: Path, priority: str, items: list[ReconcileItem]):
        by_type = {}
        for item in items:
            by_type[item.issue_type] = by_type.get(item.issue_type, 0) + 1
        lines = [f"# Priority {priority} Review Items", f"", f"**Count**: {len(items)}", f"", "## By Issue Type"]
        for t, c in sorted(by_type.items()):
            lines.append(f"- {t}: {c}")
        with open(dir / "README.md", "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    def _write_evidence_summary(self, dir: Path, items: list[ReconcileItem]):
        evidence = {
            "wiki_missing": sum(1 for i in items if not i.evidence.get("danbooru_evidence", {}).get("wiki_exists")),
            "stub_only": sum(1 for i in items if i.evidence.get("danbooru_evidence", {}).get("wiki_grounding_level") == "stub"),
            "fallback_translation": sum(1 for i in items if "fallback_translation" in i.evidence.get("risk_flags", [])),
            "single_char_alias": sum(1 for i in items if "single_char_alias" in i.evidence.get("risk_flags", [])),
            "entity_in_visual": sum(1 for i in items if "entity_in_visual" in i.evidence.get("risk_flags", [])),
        }
        with open(dir / "evidence_summary.json", "w", encoding="utf-8") as f:
            json.dump(evidence, f, ensure_ascii=False, indent=2)

    def _write_diff_summary(self, dir: Path, build_report: BuildReport):
        with open(dir / "build_diff.json", "w", encoding="utf-8") as f:
            json.dump({
                "build_id": build_report.build_id,
                "metrics": vars(build_report.metrics),
                "warnings": build_report.warnings,
                "errors": build_report.errors,
            }, f, ensure_ascii=False, indent=2)
