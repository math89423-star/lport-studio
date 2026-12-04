"""
llm_tiebreaker.py — LLM 分类决胜器 (仅低置信度 case)

职责:
  - 仅当 implication + taxonomy_map + kNN 都无法高置信度确定分类时调用
  - 输出 candidate，不可 curated
  - 强制输出 rationale 供审计

红线:
  - 不能直接写 curated=true
  - 不能覆盖 implication/kNN 的高置信度结果
  - 输出必须含 risk_flags
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class LlmTiebreakResult:
    """LLM 分类决胜结果"""
    en: str
    category: str = "unknown"
    subcategory: str = "unknown"
    confidence: str = "low"           # always low for LLM
    rationale: str = ""
    risk_flags: list[str] = field(default_factory=list)
    llm_model_used: str = ""
    error: Optional[str] = None


SYSTEM_PROMPT_LLM_TIEBREAK = """# Role
你是 Danbooru 标签分类专家。

# Task
给定一个标签的英文名和 Wiki 释义，将其分类到 L-Port 的分类体系中。

# Available categories and subcategories
{categories_description}

# Output format (JSON only)
{{"category": "...", "subcategory": "...", "rationale": "...", "risk_flags": []}}

# Rules
- 必须从上述 category 列表中选择
- subcategory 必须是对应 category 下的有效值
- 如果无法确定，使用 "unknown" 并将 risk_flags 设为 ["uncertain_classification"]
- rationale 必须用中文解释分类理由"""


class LlmTiebreaker:
    """LLM 分类决胜器。

    仅当 implication + taxonomy_map + kNN 均无法高置信度分类时调用。
    """

    def __init__(
        self,
        taxonomy: dict,
        llm_base_url: Optional[str] = None,
        llm_api_key: Optional[str] = None,
        model_name: str = "local-model",
    ):
        import os
        self._taxonomy = taxonomy
        self._base_url = llm_base_url or os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
        self._api_key = llm_api_key or os.environ.get("LLM_API_KEY", "ollama")
        self._model_name = model_name
        self._categories_desc = self._build_categories_description()

    def _build_categories_description(self) -> str:
        lines = []
        cats = self._taxonomy.get("categories", {})
        for cat_key, cat_info in cats.items():
            subcats = cat_info.get("subcategories", {})
            sub_list = ", ".join(subcats.keys())
            lines.append(f"  {cat_key}: {cat_info.get('label', cat_key)}")
            lines.append(f"    subcategories: {sub_list}")
        return "\n".join(lines)

    def resolve(
        self,
        en: str,
        wiki_hint: str = "",
        implication_parents: Optional[list[str]] = None,
        knn_results: Optional[list[dict]] = None,
    ) -> LlmTiebreakResult:
        """调用 LLM 做分类决胜"""
        try:
            from openai import OpenAI
            client = OpenAI(base_url=self._base_url, api_key=self._api_key)

            system_prompt = SYSTEM_PROMPT_LLM_TIEBREAK.format(
                categories_description=self._categories_desc
            )

            user_data = {
                "en": en,
                "wiki_hint": wiki_hint[:300] if wiki_hint else "",
                "implication_parents": implication_parents or [],
                "knn_neighbors": knn_results or [],
            }

            response = client.chat.completions.create(
                model=self._model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(user_data, ensure_ascii=False)},
                ],
                temperature=0.3,
                response_format={"type": "json_object"},
            )

            raw = response.choices[0].message.content
            parsed = json.loads(raw)

            return LlmTiebreakResult(
                en=en,
                category=parsed.get("category", "unknown"),
                subcategory=parsed.get("subcategory", "unknown"),
                confidence="low",
                rationale=parsed.get("rationale", ""),
                risk_flags=parsed.get("risk_flags", []),
                llm_model_used=self._model_name,
            )

        except Exception as e:
            return LlmTiebreakResult(en=en, error=str(e))
