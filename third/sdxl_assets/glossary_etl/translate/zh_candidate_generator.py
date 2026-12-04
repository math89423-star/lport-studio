"""
zh_candidate_generator.py — LLM 中文候选生成器

职责:
  - 当无 curated / other_names / csv_seed 可用时，调用本地 LLM 生成中文候选
  - 输出永远 candidate, _needs_review=true
  - LLM 只能输出 zh_gloss_candidate / zh_aliases_candidate / translation_rationale / risk_flags

红线:
  - LLM 禁止输出 curated=true / reviewed=true / source=danbooru / renderer_allowed=true
  - 禁止 LLM 写 en/canonical/post_count/category/rating
  - 使用结构化 JSON output
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class ZhCandidateResult:
    """LLM 生成的中文候选"""
    en: str
    zh_gloss_candidate: str = ""
    zh_aliases_candidate: list[str] = field(default_factory=list)
    translation_rationale: str = ""
    risk_flags: list[str] = field(default_factory=list)
    llm_model_used: str = ""
    error: Optional[str] = None


# System prompt for LLM Chinese candidate generation
SYSTEM_PROMPT_ZH_CANDIDATE = """# Role
你是 Danbooru 标签中文翻译专家。

# Task
为给定的英文标签生成中文翻译候选。

# Input fields
- en: 英文标签名
- wiki_hint: 英文 Wiki 描述 (可能为空)
- implication_context: 上级 implication 标签 (提供语义上下文)
- existing_zh: L-Port 现有中文翻译 (可能为空)

# Rules
1. zh_gloss_candidate: 最准确的中文释义 (2-6 个汉字)
2. zh_aliases_candidate: 同义词/简称/别称列表 (2-4 个)，禁止单字
3. 基于 wiki_hint 理解标签的视觉语义边界，不要做英文直译
4. 二次元/ACG 语境优先 — 用圈内常用中文术语而非生硬翻译
5. 如果 wiki_hint 为空且你无法确定含义，将 risk_flags 设为 ["uncertain_translation"]

# Output format (JSON only)
{"items": [{"en": "...", "zh_gloss_candidate": "...", "zh_aliases_candidate": ["..."], "rationale": "...", "risk_flags": []}]}"""


class ZhCandidateGenerator:
    """LLM 中文候选生成器。

    仅当无其他翻译来源时调用。输出永远 candidate。
    """

    def __init__(
        self,
        llm_base_url: Optional[str] = None,
        llm_api_key: Optional[str] = None,
        model_name: str = "local-model",
    ):
        import os
        self._base_url = llm_base_url or os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
        self._api_key = llm_api_key or os.environ.get("LLM_API_KEY", "ollama")
        self._model_name = model_name

    def generate(
        self,
        en: str,
        wiki_hint: str = "",
        implication_context: Optional[list[str]] = None,
        existing_zh: str = "",
    ) -> ZhCandidateResult:
        """为单个 tag 生成中文候选"""
        try:
            from openai import OpenAI
            client = OpenAI(base_url=self._base_url, api_key=self._api_key)

            payload = {
                "en": en,
                "wiki_hint": wiki_hint[:300] if wiki_hint else "",
                "implication_context": implication_context or [],
                "existing_zh": existing_zh,
            }

            response = client.chat.completions.create(
                model=self._model_name,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT_ZH_CANDIDATE},
                    {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
                ],
                temperature=0.3,
                response_format={"type": "json_object"},
            )

            raw = response.choices[0].message.content
            parsed = json.loads(raw)
            items = parsed.get("items", [])
            if not items:
                return ZhCandidateResult(en=en, error="LLM returned empty items")

            item = items[0]
            return ZhCandidateResult(
                en=en,
                zh_gloss_candidate=item.get("zh_gloss_candidate", ""),
                zh_aliases_candidate=[
                    a for a in item.get("zh_aliases_candidate", [])
                    if isinstance(a, str) and len(a) > 1
                ][:5],
                translation_rationale=item.get("rationale", ""),
                risk_flags=item.get("risk_flags", []),
                llm_model_used=self._model_name,
            )

        except Exception as e:
            return ZhCandidateResult(en=en, error=str(e))

    def generate_batch(
        self,
        entries: list[dict],
        batch_size: int = 10,
    ) -> dict[str, ZhCandidateResult]:
        """批量生成 (每批最多 batch_size 条)"""
        results: dict[str, ZhCandidateResult] = {}
        for i in range(0, len(entries), batch_size):
            batch = entries[i:i + batch_size]
            for entry in batch:
                en = entry.get("en", "")
                if en:
                    results[en] = self.generate(
                        en=entry.get("en", ""),
                        wiki_hint=entry.get("wiki_hint", ""),
                        implication_context=entry.get("implication_context"),
                        existing_zh=entry.get("existing_zh", ""),
                    )
        return results
