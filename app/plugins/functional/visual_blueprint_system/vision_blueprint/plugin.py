"""Vision Blueprint Plugin - 参考图片转视觉蓝图节点

按 node_io_contract.md §3 实现。
Phase 3: fact_card-first 契约，两阶段 LLM 管线。
"""

import logging
from datetime import datetime, timezone
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

plugins_path = Path(__file__).parent.parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

from .core.image_processor import ImageProcessor
try:
    from app.plugins.functional.common.llm.llm_client import LLMClient, DEFAULT_REQUESTED_MAX_TOKENS, detect_tier
except ImportError:
    from functional.common.llm.llm_client import LLMClient, DEFAULT_REQUESTED_MAX_TOKENS, detect_tier
from .core.skill_loader import SkillLoader
from .core.blueprint_builder import build_ir, is_thin_ir
from .core.rule_engine import run_all_guards
from .schemas import Safety


class VisionBlueprintInput(BaseModel):
    """输入 Schema - 按 node_io_contract.md §3.2"""
    image_path: Any = Field(
        description="待分析图片",
        json_schema_extra={"portType": "image_path"},
    )
    llm_config_id: str = Field(
        default="",
        description="LLM 配置",
        json_schema_extra={"portType": "enum", "options": []},
    )
    task_mode: str = Field(
        default="general",
        description="任务模式",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "通用描述", "value": "general"},
                {"label": "角色设计", "value": "character_design"},
                {"label": "构图与姿态", "value": "composition_pose"},
                {"label": "画风参考", "value": "style_reference"},
                {"label": "场景环境", "value": "scene_environment"},
                {"label": "垫图编辑", "value": "edit_base"},
            ],
        },
    )
    language: str = Field(
        default="zh",
        description="输出语言",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "中文", "value": "zh"},
                {"label": "English", "value": "en"},
            ],
        },
    )
    strict_face_guard: bool = Field(
        default=True,
        description="严格面部保护",
        json_schema_extra={"portType": "boolean"},
    )
    allow_style_abstraction: bool = Field(
        default=True,
        description="允许审美概括",
        json_schema_extra={"portType": "boolean"},
    )
    enable_image_resize: bool = Field(
        default=False,
        description="启用图片压缩",
        json_schema_extra={"portType": "boolean"},
    )
    enable_post_check: bool = Field(
        default=True,
        description="启用安全后处理自检",
        json_schema_extra={"portType": "boolean"},
    )
    requested_max_tokens: Optional[int] = Field(
        default=None,  # None → 回退到系统安全默认值 DEFAULT_REQUESTED_MAX_TOKENS
        ge=400, le=32000,
        description="输出 token 上限。留空则使用系统安全默认值。若输出被截断，可调高此值。",
        json_schema_extra={"type": "integer"},
    )
    skill_tier: str = Field(
        default="auto",
        description="Skill tier（auto=自动检测, strong=强模型脚手架, lite=弱模型脚手架）",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "自动检测", "value": "auto"},
                {"label": "强模型 (strong)", "value": "strong"},
                {"label": "弱模型 (lite)", "value": "lite"},
            ],
        },
    )


class VisionBlueprintOutput(BaseModel):
    """输出 Schema - 按 node_io_contract.md §3.3"""
    visual_blueprint: Dict[str, Any] = Field(
        description="Visual Blueprint IR v1.0",
        json_schema_extra={"portType": "json"},
    )
    vision_observation_report: Dict[str, Any] = Field(
        description="视觉观察报告",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )
    safety_report: Dict[str, Any] = Field(
        description="安全扫描报告",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )


class VisionBlueprintPlugin(PluginBase):
    def __init__(self):
        super().__init__()
        self.image_processor = ImageProcessor()
        self.llm_client = LLMClient()
        self.skill_loader = SkillLoader()

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="vision_blueprint",
            display_name="视觉蓝图",
            version="1.0.0",
            author="L-Port Team",
            description="将参考图片转换为视觉蓝图 IR。",
            tags=["蓝图", "视觉", "AI绘画", "VB", "VB_生成"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        llm_field = VisionBlueprintInput.model_fields["llm_config_id"]
        if llm_field.json_schema_extra:
            # vision_blueprint 需要 VLM 视觉能力 → 使用 VLM 配置列表
            llm_field.json_schema_extra["options"] = self.llm_client.get_vlm_config_options()
        llm_field.default = self.llm_client.get_default_vlm_config_id()
        return VisionBlueprintInput

    def get_output_schema(self) -> type[BaseModel]:
        return VisionBlueprintOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "image_path": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "llm_config_id": PluginParameterConfig(pinnable=True, importance=9, default_pinned=False),
            "task_mode": PluginParameterConfig(pinnable=True, importance=8, default_pinned=False),
            "language": PluginParameterConfig(pinnable=True, importance=7, default_pinned=False),
            "strict_face_guard": PluginParameterConfig(pinnable=True, importance=5, default_pinned=False),
            "allow_style_abstraction": PluginParameterConfig(pinnable=True, importance=4, default_pinned=False),
            "enable_image_resize": PluginParameterConfig(pinnable=True, importance=3, default_pinned=False),
            "enable_post_check": PluginParameterConfig(pinnable=True, importance=3, default_pinned=False),
            "requested_max_tokens": PluginParameterConfig(pinnable=True, importance=0, default_pinned=False, advanced=True),
            "skill_tier": PluginParameterConfig(pinnable=True, importance=2, default_pinned=False, advanced=True),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """执行 Vision Blueprint 核心管线（fact_card-first 契约）。

        Pipeline:
        1. 图片编码 → base64
        2. Stage 1: VLM 提取 fact_card + 叙事（单次调用，fact_card-first skill）
        3. IR 构造 + Pydantic 校验
        4. Rule Engine 运行 4 类 safety guard
        5. 返回 visual_blueprint + vision_observation_report + safety_report
        """
        image_path = inputs.get("image_path")
        llm_config_id = inputs.get("llm_config_id", "")
        task_mode = inputs.get("task_mode", "general")
        language = inputs.get("language", "zh")
        strict_face_guard = inputs.get("strict_face_guard", True)
        allow_style_abstraction = inputs.get("allow_style_abstraction", True)
        enable_image_resize = inputs.get("enable_image_resize", False)
        enable_post_check = inputs.get("enable_post_check", True)
        effective_requested = inputs.get("requested_max_tokens") or DEFAULT_REQUESTED_MAX_TOKENS
        skill_tier_override = inputs.get("skill_tier", "auto")

        observation = {
            "stage": "init",
            "image_encoded": False,
            "llm_called": False,
            "ir_built": False,
            "guards_run": False,
            "errors": [],
        }

        # Step 1: 获取 LLM 配置（需先于图片编码，Ollama 等本地 provider 需强制压缩）
        try:
            llm_config = self.llm_client.get_llm_config_from_db(llm_config_id)
            logger.debug("LLM config: %s", {**llm_config, "api_key": llm_config.get("api_key", "")[:8] + "***"})
        except Exception as e:
            observation["errors"].append(f"LLM 配置获取失败: {e}")
            return self._error_output(observation)

        # 检测模型 tier
        tier = skill_tier_override if skill_tier_override != "auto" else detect_tier(llm_config)

        logger.warning(
            "[vision_blueprint] ========== 接收输入 ==========\n"
            "  image_path: %s | task_mode: %s | language: %s\n"
            "  llm_config_id: %s | tier: %s | strict_face_guard: %s | allow_style_abstraction: %s\n"
            "  enable_image_resize: %s | enable_post_check: %s",
            image_path, task_mode, language, llm_config_id, tier,
            strict_face_guard, allow_style_abstraction, enable_image_resize, enable_post_check,
        )

        # Step 2: 编码图片（Ollama/LM Studio 自动压缩，可从配置页覆盖尺寸）
        _provider = llm_config.get("provider", "")
        _force_dim = None
        if _provider in ("ollama", "lmstudio", "llama"):
            _configured_dim = llm_config.get("vlm_resize_max_dim")
            _force_dim = _configured_dim if _configured_dim else 1024
        elif not enable_image_resize:
            # 云端 VLM 默认压到 2048 长边：各家云 VLM 内部也是缩到 ~1568-2048 再切 tile，
            # 传 4K/8K 原图只烧 token 不涨精度（巨图曾直接打爆下游）。显式开 resize 的走原策略。
            _force_dim = 2048
        try:
            image_base64, image_mime = self.image_processor.encode_image(
                image_path, enable_image_resize or (_force_dim is not None),
                force_resize_max_dim=_force_dim,
            )
            observation["image_encoded"] = True
            observation["image_mime"] = image_mime
            img_kb = len(image_base64) / 1024
            logger.debug("image encoded: %d KB base64, mime=%s, resize=%s, force_dim=%s",
                         img_kb, image_mime,
                         enable_image_resize or (_force_dim is not None), _force_dim)
        except Exception as e:
            observation["errors"].append(f"图片编码失败: {e}")
            return self._error_output(observation)

        # Step 3: 加载 skill + 调用 VLM
        try:
            skill_content = self.skill_loader.load_skill("vision_core", language, tier=tier)
            if skill_content is None:
                observation["errors"].append("vision_core.zh.md skill 文件未找到")
                return self._error_output(observation)

            system_prompt = skill_content.replace("{task_mode}", task_mode).replace(
                "{language}", language
            )

            if allow_style_abstraction:
                system_prompt += "\n\n## 风格描述策略\n你可以对画风进行概括性描述（如\"日系二次元\"、\"写实油画\"），无需逐像素展开。"
            else:
                system_prompt += "\n\n## 风格描述策略\n请对画风进行精确、具体的描述，避免使用概括性术语。详细列出线稿风格、上色方式、阴影处理、材质表现等。"

            if language == "zh":
                user_prompt = "请分析这张图片，按 skill 要求输出完整 JSON（必须是纯 json 格式，不要 markdown 代码块）。"
            else:
                user_prompt = "Analyze this image and output the complete JSON as specified. Must be pure json format, no markdown fences."

            raw_response, truncation_info, _ = None, None, None
            ir = None
            # 最多 2 次：首轮空洞叙事（thinking 模型偶发）则追加短促重试一次
            for attempt in (1, 2):
                if attempt == 2:
                    user_prompt = user_prompt + "（上次输出叙事为空，请完整输出全部维度叙事，不要省略）"
                raw_response, truncation_info, _ = await self.llm_client.call_api(
                    llm_config=llm_config,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    image_base64=image_base64,
                    image_mime=image_mime,
                    requested_max_tokens=effective_requested,
                )
                observation["llm_called"] = True

                # 截断诊断：在 build_ir 前判定，把 hint 写进 observation
                if truncation_info:
                    observation["errors"].append(truncation_info["hint"])
                    return self._error_output(observation)

                try:
                    ir = build_ir(raw_response, task_mode, language)
                except Exception as e:
                    observation["errors"].append(f"IR 构造/校验失败(第{attempt}次): {e}")
                    observation["llm_raw_preview"] = (raw_response or "")[:500]
                    ir = None
                    continue
                if not is_thin_ir(ir):
                    break
                observation["errors"].append(f"第{attempt}次叙事空洞，重试")
                ir = None

            if ir is None:
                return self._error_output(observation)

        except Exception as e:
            err_detail = getattr(e, "to_dict", None)
            observation["errors"].append(
                f"LLM 调用失败: {err_detail() if callable(err_detail) else str(e)}"
            )
            return self._error_output(observation)

        # Step 4: IR 已在重试环内构造完成，仅登记
        observation["ir_built"] = True
        observation["subject_count"] = len(ir.fact_card.subjects) if ir.fact_card else 0

        # Step 5: 运行 Rule Engine（enable_post_check 关闭时全部跳过）
        try:
            if enable_post_check:
                safety = run_all_guards(ir, strict_face_guard=strict_face_guard)
                observation["guards_run"] = True
            else:
                safety = Safety()
                observation["guards_run"] = False
            ir.safety = safety
        except Exception as e:
            observation["errors"].append(f"Rule Engine 运行失败: {e}")
            return self._error_output(observation)

        # Step 6: 返回
        ir_dict = ir.model_dump()
        pn = ir_dict.get("panoramic_narrative", {})
        fc = ir_dict.get("fact_card") or {}
        logger.warning(
            "[vision_blueprint] ========== 输出结果 ==========\n"
            "  subject_count: %d | task_mode: %s\n"
            "  panoramic_narrative EN(%d chars): %s\n"
            "  fact_card subjects: %d | scene: %s | style: %s\n"
            "  safety: face=%s blur=%s sdxl=%s",
            observation.get("subject_count", 0), task_mode,
            len(pn.get("en", "")), (pn.get("en", "") or "")[:200],
            len(fc.get("subjects") or []),
            fc.get("scene", {}).get("type", "N/A") if fc else "N/A",
            fc.get("style", {}).get("medium", "N/A") if fc else "N/A",
            safety.face_guard.status, safety.blur_scope_guard.status, safety.sdxl_pollution_risk.status,
        )
        return {
            "visual_blueprint": ir_dict,
            "vision_observation_report": observation,
            "safety_report": safety.model_dump(),
        }

    def _error_output(self, observation: Dict[str, Any]) -> Dict[str, Any]:
        """构造错误时的占位输出，保持输出端口结构完整。"""
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {
            "visual_blueprint": {
                "meta": {
                    "source_type": "image",
                    "task_mode": "general",
                    "language": "zh",
                    "version": "1.0.0",
                    "created_at": now,
                    "producer_node": "vision_blueprint_node",
                },
                "panoramic_narrative": {"cn": "", "en": ""},
                "dimension_narratives": {
                    "entity_count": {"cn": "", "en": ""},
                    "character": {"cn": "", "en": ""},
                    "composition": {"cn": "", "en": ""},
                    "pose": {"cn": "", "en": ""},
                    "outfit": {"cn": "", "en": ""},
                    "scene": {"cn": "", "en": ""},
                    "lighting": {"cn": "", "en": ""},
                    "style": {"cn": "", "en": ""},
                    "director_notes": {"cn": "", "en": ""},
                },
                "fact_card": None,
                "provenance": {
                    "user_stated_fields": [],
                    "visual_observed_fields": [],
                    "inferred_fields": [],
                    "defaulted_fields": [],
                    "low_confidence_fields": [],
                },
                "safety": {
                    "face_guard": {"status": "fail", "issues": observation.get("errors", [])},
                    "blur_scope_guard": {"status": "pass", "issues": []},
                    "story_risk": {"status": "pass", "terms": []},
                    "sdxl_pollution_risk": {"status": "pass", "terms": []},
                },
                "model_targets": {"cloud": None, "flux": None, "sdxl": None},
            },
            "vision_observation_report": observation,
            "safety_report": {
                "face_guard": {"status": "fail", "issues": observation.get("errors", [])},
                "blur_scope_guard": {"status": "pass", "issues": []},
                "story_risk": {"status": "pass", "terms": []},
                "sdxl_pollution_risk": {"status": "pass", "terms": []},
            },
        }


if __name__ == "__main__":
    import asyncio
    import json
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()

    if args.json:
        inputs = json.loads(args.json)
        plugin = VisionBlueprintPlugin()
        result = asyncio.run(plugin.execute(inputs, {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
