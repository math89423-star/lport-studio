"""
pipeline_static_reviewer 插件 — Phase A 静态审查 reviewer

契约:
  - 无 tools
  - 无 DB write
  - 无 AssetService query
  - 无 checkpoint query
  - 只消费输入的 InspectionContextPack
  - 输出 ReviewProposalIR JSON
"""

import json as _json
from pathlib import Path
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field
import sys

plugins_path = Path(__file__).parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

try:
    from app.plugins.functional.common.llm.llm_client import LLMClient, DEFAULT_REQUESTED_MAX_TOKENS
except ImportError:
    from functional.common.llm.llm_client import LLMClient, DEFAULT_REQUESTED_MAX_TOKENS

try:
    from app.plugins.functional.pipeline_static_reviewer.schema import (
        InspectionContextPackInput,
        ReviewProposalIROutput,
    )
except ImportError:
    from functional.pipeline_static_reviewer.schema import (
        InspectionContextPackInput,
        ReviewProposalIROutput,
    )


# ── Plugin ─────────────────────────────────────────────────────────

class PipelineStaticReviewerPlugin(PluginBase):
    """静态审查 reviewer — 接收 ContextPack，调用 LLM 输出 ReviewProposalIR。

    不做任何外部查询，不写数据库，不调用工具。
    """

    def __init__(self):
        super().__init__()
        self.llm_client = LLMClient()
        self._prompt_cache: Optional[str] = None

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="pipeline_static_reviewer",
            display_name="管线静态审查",
            version="0.1.0",
            author="L-Port",
            description="LLM 驱动管线静态审查：参数有效性/参数一致性/资源可行性/链路一致性/意图保真度。",
            tags=["审查", "巡检", "静态分析", "Phase A"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return InspectionContextPackInput

    def get_output_schema(self) -> type[BaseModel]:
        return ReviewProposalIROutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "run_id": PluginParameterConfig(
                pinnable=False, importance=10, default_pinned=False,
            ),
            "pack_hash": PluginParameterConfig(
                pinnable=False, importance=10, default_pinned=False,
            ),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """执行静态审查。

        1. 提取 context_pack (从 inputs 直接获得)
        2. 获取 LLM 配置
        3. 加载系统 prompt (prompt.md)
        4. 构建 user prompt (context_pack JSON)
        5. 调用 LLM (json_mode=True)
        6. 解析响应为 ReviewProposalIR，打包返回
        """
        # Step 1: 提取 context_pack
        # inputs 本身就是 InspectionContextPackInput 的展开字段
        # 我们将整个 inputs 重建为 context_pack 传给 LLM
        context_pack = inputs

        # Step 2: 获取 LLM 配置
        llm_config_id = context.get("reviewer_llm_config_id") or inputs.get("_llm_config_id", "")
        try:
            llm_config = self.llm_client.get_llm_config_from_db(llm_config_id)
        except Exception:
            # fallback: use default LLM config
            llm_config = self.llm_client.get_llm_config_from_db("")

        # Step 3: 加载系统 prompt
        system_prompt = self._load_prompt()

        # Step 4: 构建 user prompt — 将 context_pack 序列化为 JSON
        # 只传关键字段，避免 evidence_index 完整 Pydantic 模型嵌套
        pack_for_llm = self._serialize_pack_for_llm(context_pack)
        user_prompt = (
            "请审查以下 InspectionContextPack：\n\n"
            f"{_json.dumps(pack_for_llm, ensure_ascii=False, indent=2)}\n\n"
            "请输出符合 ReviewProposalIR 格式的 JSON。只输出 JSON，不要 markdown 代码块。"
        )

        # Step 5: 调用 LLM
        effective_tokens = DEFAULT_REQUESTED_MAX_TOKENS
        raw_response, truncation_info, _ = await self.llm_client.call_api(
            llm_config=llm_config,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            requested_max_tokens=effective_tokens,
            json_mode=True,
        )

        # 尝试解析 JSON（即使 LLM 用了 markdown fence，也尝试提取）
        raw_llm_output = self._extract_json(raw_response)

        # Step 6: 返回 — 包含原始输出供 lint 使用
        return {
            "raw_llm_output": raw_llm_output if isinstance(raw_llm_output, dict) else raw_response,
            "run_id": context_pack.get("run_id", ""),
            "pack_hash": context_pack.get("pack_hash", ""),
            "truncation_info": truncation_info,
        }

    # ── helpers ─────────────────────────────────────────────────

    def _load_prompt(self) -> str:
        """加载 prompt.md 内容（缓存）。"""
        if self._prompt_cache is not None:
            return self._prompt_cache
        prompt_path = Path(__file__).parent / "prompt.md"
        if prompt_path.exists():
            self._prompt_cache = prompt_path.read_text(encoding="utf-8")
        else:
            self._prompt_cache = "You are an L-Port static review agent. Output ReviewProposalIR JSON."
        return self._prompt_cache

    def _serialize_pack_for_llm(self, context_pack: Dict[str, Any]) -> Dict[str, Any]:
        """将 context_pack 序列化为 LLM 可消费的 JSON 友好格式。

        处理 Pydantic 模型嵌套：EvidenceFact 需要转为 dict。
        """
        pack_for_llm: Dict[str, Any] = {}
        # 关键字段
        for key in ("run_id", "pack_hash", "pack_mode", "truncated", "token_budget"):
            if key in context_pack:
                pack_for_llm[key] = context_pack[key]

        # 各 section: 将 EvidenceFact 转为 dict
        for section in ("run_meta", "param_sheet", "node_chain", "physical_assets", "runtime_env"):
            section_data = context_pack.get(section, [])
            if isinstance(section_data, list):
                pack_for_llm[section] = [
                    f if isinstance(f, dict) else f.model_dump() if hasattr(f, 'model_dump') else str(f)
                    for f in section_data
                ]
            else:
                pack_for_llm[section] = []

        # target_index (直接 dict)
        pack_for_llm["target_index"] = context_pack.get("target_index", {})

        # evidence_index — 只传 evidence_id 列表，不传完整对象
        evidence_index = context_pack.get("evidence_index", {})
        if isinstance(evidence_index, dict):
            pack_for_llm["evidence_ids"] = sorted(evidence_index.keys())
        else:
            pack_for_llm["evidence_ids"] = []

        return pack_for_llm

    @staticmethod
    def _extract_json(raw_response: str) -> Any:
        """从 LLM 响应中提取 JSON 对象。"""
        if not raw_response:
            return raw_response
        text = raw_response.strip()

        # 尝试直接解析
        try:
            return _json.loads(text)
        except _json.JSONDecodeError:
            pass

        # 尝试移除 markdown fence
        if text.startswith("```"):
            # 找到第一个 ``` 和最后一个 ```
            lines = text.split("\n")
            # 去掉第一行 (```json 或 ```)
            if lines[0].startswith("```"):
                lines = lines[1:]
            # 去掉最后一行 (```)
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines)
            try:
                return _json.loads(text)
            except _json.JSONDecodeError:
                pass

        # 返回原始文本
        return raw_response


# ── CLI 入口 ──────────────────────────────────────────────────────

if __name__ == "__main__":
    import asyncio
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input (InspectionContextPack)")
    args = parser.parse_args()

    if args.json:
        inputs = _json.loads(args.json)
        plugin = PipelineStaticReviewerPlugin()
        result = asyncio.run(plugin.execute(inputs, {}))
        print(_json.dumps(result, ensure_ascii=False, indent=2))
