"""Context-aware score gates for DecomposedHybridRetriever.

Extracted from decomposed_retriever.py to keep the main class under 1500 lines.
All gates share a common interface: apply(aggregated, query) → mutate scores.
"""

from __future__ import annotations

from typing import List, Dict, Set


class ContextGateApplier:
    """Apply context-aware score penalties/gates to aggregated tag results.

    Each gate checks specific tag(s) against query context and suppresses
    false positives by crashing their scores to 0.001.

    The apply() method runs all gates and returns a score_changes trace list.
    """

    # ── Generic-specific suppression map ─────────────────────────

    GENERIC_SPECIFIC_MAP: Dict[str, set] = {
        "lantern": {"sky_lantern", "floating_lantern", "river_lantern",
                    "palace_lantern", "chinese_lantern"},
        "boat": {"painted_pleasure_boat", "sailboat", "rowing_boat",
                 "fishing_boat"},
        "umbrella": {"oil-paper_umbrella", "parasol", "beach_umbrella"},
    }

    # ── Main entry point ─────────────────────────────────────────

    @classmethod
    def apply(cls, aggregated: Dict[str, dict], query: str,
              units: List = None) -> List[dict]:
        """Run all context gates. Returns score_changes trace list."""
        score_changes: List[dict] = []

        # Generic suppression
        cls._apply_generic_suppression(aggregated, score_changes)

        # Context-aware penalties
        cls._apply_longhair_context_penalty(aggregated, query, score_changes)
        cls._apply_zzz_context_gate(aggregated, query, score_changes)
        cls._apply_beard_context_exclusion(aggregated, query, score_changes)
        cls._apply_gold_context_gate(aggregated, query, score_changes)
        cls._apply_wind_context_gate(aggregated, query, score_changes)
        cls._apply_serious_context_gate(aggregated, query, score_changes)
        cls._apply_ip_franchise_gate(aggregated, query, score_changes)
        cls._apply_mustache_context_gate(aggregated, query, score_changes)
        cls._apply_horns_context_gate(aggregated, query, score_changes)
        cls._apply_table_context_gate(aggregated, query, score_changes)

        return score_changes

    # ── Generic suppression ──────────────────────────────────────

    @classmethod
    def _apply_generic_suppression(cls, aggregated: Dict[str, dict],
                                    score_changes: List[dict]):
        """Suppress generic tags when specific counterparts are present.

        Only applies when:
        1. The generic tag is NOT from a unit_exact match
        2. At least one specific counterpart exists with score > 0.1
        3. The generic tag's score is not already dominant (>1.5x specific)
        """
        for generic_en, specifics in cls.GENERIC_SPECIFIC_MAP.items():
            if generic_en not in aggregated:
                continue

            generic_result = aggregated[generic_en]

            # Immunity: unit_exact match means query explicitly names generic
            if generic_result.get("matched_source") == "unit_exact":
                continue

            # Find any specific counterpart in results
            found_specific = None
            for spec_en in specifics:
                if spec_en in aggregated and aggregated[spec_en].get("score", 0) > 0.1:
                    found_specific = spec_en
                    break

            if found_specific is None:
                continue

            specific_score = aggregated[found_specific].get("score", 0)
            generic_score = generic_result.get("score", 0)

            # Don't suppress if generic is clearly dominant (>1.5x)
            if generic_score > specific_score * 1.5:
                continue

            score_before = generic_score
            generic_result["score"] = 0.001
            generic_result.setdefault("warnings", []).append(
                f"generic_suppressed_by:{found_specific}"
            )
            score_changes.append({
                "tag": generic_en,
                "score_before": score_before,
                "score_after": 0.001,
                "source": generic_result.get("matched_source", ""),
                "reason": f"generic_suppressed_by:{found_specific}",
            })

    # ── Context-aware penalties ──────────────────────────────────

    @classmethod
    def _apply_longhair_context_penalty(cls, aggregated: Dict[str, dict],
                                         query: str, score_changes: List[dict]):
        """Penalize long_hair when query describes 'short hair with long locks'."""
        if "long_hair" not in aggregated:
            return
        if "短发" not in query:
            return
        import re as _re
        if _re.search(r'短发.*长发[绺束缕]', query):
            result = aggregated["long_hair"]
            sb = result["score"]
            result["score"] = 0.001
            result.setdefault("warnings", []).append("longhair_downgraded_by_context")
            score_changes.append({
                "tag": "long_hair", "score_before": sb, "score_after": 0.001,
                "source": result.get("matched_source", ""),
                "reason": "longhair_context_penalty",
            })

    @classmethod
    def _apply_zzz_context_gate(cls, aggregated: Dict[str, dict],
                                 query: str, score_changes: List[dict]):
        """Suppress zenless_zone_zero when ZZZ is used in sleep context."""
        if "zenless_zone_zero" not in aggregated:
            return
        if "ZZZ" not in query:
            return
        _sleep = ["睡眠", "睡觉", "呼噜", "梦", "困", "打呼", "熟睡", "催眠"]
        if any(w in query for w in _sleep):
            result = aggregated["zenless_zone_zero"]
            sb = result["score"]
            result["score"] = 0.001
            result.setdefault("warnings", []).append("zzz_sleep_context_gate")
            score_changes.append({
                "tag": "zenless_zone_zero", "score_before": sb, "score_after": 0.001,
                "source": result.get("matched_source", ""),
                "reason": "zzz_context_gate",
            })

    @classmethod
    def _apply_beard_context_exclusion(cls, aggregated: Dict[str, dict],
                                        query: str, score_changes: List[dict]):
        """Suppress beard when query describes whisker-like markings."""
        if "beard" not in aggregated:
            return
        import re as _re
        if _re.search(r'胡须[状纹]', query) or _re.search(r'面纹', query):
            result = aggregated["beard"]
            sb = result["score"]
            result["score"] = 0.001
            result.setdefault("warnings", []).append("beard_excluded_by_context")
            score_changes.append({
                "tag": "beard", "score_before": sb, "score_after": 0.001,
                "source": result.get("matched_source", ""),
                "reason": "beard_context_exclusion",
            })

    # ── H4 Domain-specific gates ─────────────────────────────────

    @classmethod
    def _apply_gold_context_gate(cls, aggregated: Dict[str, dict],
                                  query: str, score_changes: List[dict]):
        """Suppress gold when context is lighting/color, not material."""
        if "gold" not in aggregated:
            return

        _light = ["晨光", "阳光", "光芒", "天色", "天空", "滤镜",
                  "氛围", "色调", "光照", "光线", "夕阳", "日出",
                  "霞光", "余晖", "光辉", "暖光", "曙光", "暮光"]
        _mat = ["金质", "金饰", "黄金材质", "金属", "金项链",
                "金手镯", "金条", "金币", "金冠", "金锁"]
        _gold_neg = ["不是黄金", "不是金", "没有金线", "没有金质", "没有金锁",
                     "不要金饰", "不要黄金", "没有黄金", "禁止黄金",
                     "不要出现任何金", "绝对不要黄金", "没有佩戴任何金"]
        _color_units = ["金色", "明黄色", "金黄色", "淡金色", "金灿灿"]

        result = aggregated["gold"]
        mu = result.get("matched_unit", "")

        trigger_light = any(w in query for w in _light) and not any(w in query for w in _mat)
        trigger_neg = any(w in query for w in _gold_neg)
        trigger_color = any(cu in (mu or "") for cu in _color_units)

        if trigger_light or trigger_neg or trigger_color:
            sb = result["score"]
            result["score"] = 0.001
            reason = "gold_lighting" if trigger_light else (
                "gold_negation" if trigger_neg else "gold_color_unit")
            result.setdefault("warnings", []).append(f"gold_context_gate:{reason}")
            score_changes.append({
                "tag": "gold", "score_before": sb, "score_after": 0.001,
                "source": result.get("matched_source", ""),
                "matched_unit": mu,
                "reason": f"gold_context_gate:{reason}",
            })

    @classmethod
    def _apply_wind_context_gate(cls, aggregated: Dict[str, dict],
                                  query: str, score_changes: List[dict]):
        """Suppress wind when matched_unit is style compound, not weather."""
        if "wind" not in aggregated:
            return
        result = aggregated["wind"]
        mu = result.get("matched_unit", "")
        source = result.get("matched_source", "")
        _style = ["风格", "画风", "水彩", "赛博朋克", "写实",
                  "浮世绘", "油画风", "水墨风", "漫画风", "插画风"]
        if any(w in (mu or "") for w in _style) and source != "unit_exact":
            sb = result["score"]
            result["score"] = 0.001
            result.setdefault("warnings", []).append("wind_style_context_gate")
            score_changes.append({
                "tag": "wind", "score_before": sb, "score_after": 0.001,
                "source": source, "matched_unit": mu,
                "reason": "wind_style_context_gate",
            })

    @classmethod
    def _apply_serious_context_gate(cls, aggregated: Dict[str, dict],
                                     query: str, score_changes: List[dict]):
        """Suppress serious when query explicitly negates seriousness."""
        if "serious" not in aggregated:
            return
        import re as _re
        _pats = [
            r'不[太很]?严肃', r'并不[是很]?严肃', r'一点也不严肃',
            r'一点都不严肃', r'绝对不是严肃', r'绝非严肃', r'但不严肃',
            r'没有[一点]?严肃', r'不是严肃[的]', r'并非严肃',
            r'毫无严肃', r'完全不严肃', r'不要.*严肃', r'严肃.*不存在',
        ]
        if any(_re.search(p, query) for p in _pats):
            result = aggregated["serious"]
            sb = result["score"]
            result["score"] = 0.001
            result.setdefault("warnings", []).append("serious_negation_context_gate")
            score_changes.append({
                "tag": "serious", "score_before": sb, "score_after": 0.001,
                "source": result.get("matched_source", ""),
                "matched_unit": result.get("matched_unit", ""),
                "reason": "serious_negation_context_gate",
            })

    @classmethod
    def _apply_ip_franchise_gate(cls, aggregated: Dict[str, dict],
                                  query: str, score_changes: List[dict]):
        """Suppress IP/franchise tags when context is style reference or negation."""
        _IP_PATS = {
            'genshin_impact': [
                r'原神风', r'原神感', r'像原神', r'原神[的]?(?:风格|画风)',
                r'不是原神', r'不要原神', r'绝对[不没].*原神', r'禁止.*原神',
                r'封杀.*原神', r'彻底.*原神.*标签',
            ],
            'zenless_zone_zero': [
                r'不是绝区零', r'不要绝区零', r'禁止.*绝区零',
                r'封杀.*绝区零', r'彻底.*绝区零.*标签',
            ],
            'honkai:_star_rail': [
                r'不是星穹铁道', r'不要.*星穹铁道', r'禁止.*星穹铁道',
            ],
        }
        import re as _re
        for tag, patterns in _IP_PATS.items():
            if tag not in aggregated:
                continue
            if any(_re.search(p, query) for p in patterns):
                result = aggregated[tag]
                sb = result["score"]
                result["score"] = 0.001
                result.setdefault("warnings", []).append("ip_franchise_gate:style_or_negation")
                score_changes.append({
                    "tag": tag, "score_before": sb, "score_after": 0.001,
                    "source": result.get("matched_source", ""),
                    "matched_unit": result.get("matched_unit", ""),
                    "reason": "ip_franchise_gate:style_or_negation",
                })

    # ── Residual gates (H2.8) ────────────────────────────────────

    @classmethod
    def _apply_mustache_context_gate(cls, aggregated: Dict[str, dict],
                                      query: str, score_changes: List[dict]):
        """Suppress mustache when context is fake prop or whisker markings."""
        if "mustache" not in aggregated:
            return
        import re as _re
        _pats = [
            r'假胡子', r'胡须状', r'胡须纹', r'像胡须', r'猫须[状纹]',
            r'no mustache', r'没有[真]?胡子', r'不是胡子',
            r'不要.*mustache', r'不要.*胡子',
        ]
        if any(_re.search(p, query) for p in _pats):
            result = aggregated["mustache"]
            sb = result["score"]
            result["score"] = 0.001
            result.setdefault("warnings", []).append("mustache_context_gate")
            score_changes.append({
                "tag": "mustache", "score_before": sb, "score_after": 0.001,
                "source": result.get("matched_source", ""),
                "matched_unit": result.get("matched_unit", ""),
                "reason": "mustache_context_gate",
            })

    @classmethod
    def _apply_horns_context_gate(cls, aggregated: Dict[str, dict],
                                   query: str, score_changes: List[dict]):
        """Suppress horns when context is food, hair, or explicit negation."""
        if "horns" not in aggregated:
            return
        import re as _re
        _pats = [
            r'牛角面包', r'可颂', r'croissant',
            r'角状发', r'双角发髻', r'发髻.*角', r'角.*发髻',
            r'像角', r'像.*角一样', r'角状',
            r'no horns', r'不是.*角', r'没有.*角', r'不要.*角',
            r'不是真正的角', r'没有实体.*角', r'非.*角',
        ]
        if any(_re.search(p, query) for p in _pats):
            result = aggregated["horns"]
            sb = result["score"]
            result["score"] = 0.001
            result.setdefault("warnings", []).append("horns_context_gate")
            score_changes.append({
                "tag": "horns", "score_before": sb, "score_after": 0.001,
                "source": result.get("matched_source", ""),
                "matched_unit": result.get("matched_unit", ""),
                "reason": "horns_context_gate",
            })

    @classmethod
    def _apply_table_context_gate(cls, aggregated: Dict[str, dict],
                                   query: str, score_changes: List[dict]):
        """Suppress table when context is virtual/UI/data, not furniture."""
        if "table" not in aggregated:
            return
        import re as _re
        _pats = [
            r'数据表格', r'UI 表格', r'表格线', r'spreadsheet',
            r'data table', r'虚拟.*表', r'数字化.*表',
            r'不是.*桌子', r'不是.*桌', r'没有.*桌子', r'没有.*桌',
            r'不要.*桌子', r'不要.*桌',
        ]
        if any(_re.search(p, query) for p in _pats):
            result = aggregated["table"]
            sb = result["score"]
            result["score"] = 0.001
            result.setdefault("warnings", []).append("table_context_gate")
            score_changes.append({
                "tag": "table", "score_before": sb, "score_after": 0.001,
                "source": result.get("matched_source", ""),
                "matched_unit": result.get("matched_unit", ""),
                "reason": "table_context_gate",
            })
