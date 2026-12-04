"""Intent Divergence Plugin (v1.0) — 用户意图 + 参考图 → 全景视觉叙事

按 VBS IR 节点重构裁定  Phase 2 实现。
前置发散节点: 接收原始用户意图 (可能简陋/非标准/含参考图)，
输出已完成发散的 narrative_text，供下游 intent_blueprint v3.0 结构化。

管线:
  1. 参考图? → VLM 逐张分析（最多 6 张）→ 自然语言描述
  2. 组装上下文: 用户原话 + 各图描述 + 图片修改指令 + 发散力度
  3. LLM 发散（强模型 DEV v2.0，temperature 默认 0.85）→ 全景视觉叙事 (覆盖 15 维)
  4. Self-Eval 闸门（强模型固定执行）
  5. 输出 narrative_text
"""

from datetime import datetime, timezone
from pydantic import BaseModel, Field, field_validator
from typing import Dict, Any, List, Optional
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

try:
    from app.plugins.functional.common.llm.llm_client import (
        LLMClient, DEFAULT_REQUESTED_MAX_TOKENS,
    )
except ImportError:
    from functional.common.llm.llm_client import (
        LLMClient, DEFAULT_REQUESTED_MAX_TOKENS,
    )

from .core.skill_loader import load_skill


# ── VLM 图片分析 prompt (复用 Agent 侧 VLM_ATTACHMENT_PROMPT 结构) ──────────
_VLM_IMAGE_DESCRIPTION_PROMPT = (
    "请用中文详细描述这张图片的视觉内容，作为下游生图模型的视觉参考。\n"
    "描述应包括以下维度：\n"
    "1. 主体/角色特征：角色身份、数量、性别、大致年龄、外貌特征（发型/发色/发长/瞳色/肤色/耳朵等）\n"
    "2. 服装配饰：款式、颜色、材质、花纹、宝石、配饰\n"
    "3. 姿态动作：身体姿势、重心、手部动作、动态细节\n"
    "4. 表情眼神：情绪、眼神方向、嘴角、眉\n"
    "5. 场景环境：地点、时间感、天气、背景元素、空间层次\n"
    "6. 构图方式：视角、景别、主体位置、视觉引导线\n"
    "7. 光影处理：光源方向、色温、明暗分布、轮廓光、阴影软硬、高光处理\n"
    "8. 色彩倾向：主色、辅色、点缀色、饱和度、冷暖关系\n"
    "9. 笔触/渲染质感：赛璐珞平涂/厚涂/水彩/渐变/薄涂等\n"
    "10. 线条特征：线条粗细、是否勾线、线条颜色、工整/速写感\n"
    "11. 任何可能对创作意图有用的视觉细节\n"
    "\n"
    "语言规则：\n"
    "- 聚焦可复现的客观视觉事实，不要主观评价\n"
    "- 用具体的视觉描述代替抽象形容词。例如不说「梦幻的氛围」，说「粉紫色柔光从拱形窗斜射入室，形成朦胧光雾」\n"
    "- 每个维度如果无法从图片中确定，写「无法判断」，不要猜测\n"
    "- 输出一段连贯的自然语言描述（中文，200-400 字），不要 JSON，不要列表"
)


class IntentDivergenceInput(BaseModel):
    """输入 Schema — 前置发散节点 v1.1

    接收用户原始意图 (可能简陋/非标准) + 可选参考图。
    v1.1: 精简参数 — 移除 task_mode / divergence_level / requested_max_tokens。
    """
    user_intent_text: str = Field(
        default="",
        description="用户原始意图描述 (可极简, 可口语, 可含黑话/圈子术语)",
        json_schema_extra={"portType": "text", "format": "textarea"},
    )
    reference_images: Optional[List[str]] = Field(
        default=None,
        description="参考图片 (可选, 最多 6 张；逐张 VLM 分析后一起喂进发散)",
        json_schema_extra={"portType": "image"},
    )
    user_image_instruction: str = Field(
        default="",
        description="用户对参考图的修改/约束指令 (如 '换成女仆装' / '用这个画风画一个少女')",
        json_schema_extra={"portType": "text"},
    )
    llm_config_id: str = Field(
        default="",
        description="LLM 配置 (文本发散)",
        json_schema_extra={"portType": "enum", "options": []},
    )
    vlm_config_id: str = Field(
        default="",
        description="VLM 配置 (图片分析, 留空则复用 LLM 配置)",
        json_schema_extra={"portType": "enum", "options": []},
    )
    skill_tier: str = Field(
        default="strong",
        description="Skill 档位（已固定 strong：lite 档退役，逐字忽略传入值）",
        json_schema_extra={
            "portType": "enum",
            "options": [{"label": "Director Dev (强模型，固定)", "value": "strong"}],
        },
    )
    temperature: float = Field(
        default=0.85,
        description="发散采样温度（结构化节点用 0.2；发散要出细节，默认 0.85，范围 0.2-1.2）",
        json_schema_extra={"portType": "number", "advanced": True},
    )

    @field_validator("reference_images", mode="before")
    @classmethod
    def _normalize_reference_images(cls, v: Any) -> Optional[List[str]]:
        """参考图统一成「路径字符串列表」：接受单张字符串/上传控件对象/混合列表，
        前端 {name, path, url, ...} 取 path 或 url；上限 6 张（与 Suli 方案一致）。"""
        if v is None:
            return None
        items = list(v) if isinstance(v, (list, tuple)) else [v]
        out: List[str] = []
        for it in items:
            if isinstance(it, str):
                s_ = it.strip()
            elif isinstance(it, dict):
                s_ = str(it.get("path") or it.get("url") or "").strip()
            else:
                s_ = str(it or "").strip()
            if s_:
                out.append(s_)
        return out[:6] or None


class IntentDivergenceOutput(BaseModel):
    """输出 Schema — 前置发散节点 v1.0"""
    narrative_text: str = Field(
        description="已发散的全景视觉叙事文本，供下游 intent_blueprint 结构化",
        json_schema_extra={"portType": "text"},
    )
    divergence_report: Dict[str, Any] = Field(
        default_factory=dict,
        description="发散过程诊断信息",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )


class IntentDivergencePlugin(PluginBase):
    def __init__(self):
        super().__init__()
        self.llm_client = LLMClient()
        # ImageProcessor 延迟导入，避免 vision_blueprint 未安装时报错
        self._image_processor = None

    @property
    def image_processor(self):
        if self._image_processor is None:
            from functional.visual_blueprint_system.vision_blueprint.core.image_processor import (
                ImageProcessor,
            )
            self._image_processor = ImageProcessor()
        return self._image_processor

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="intent_divergence",
            display_name="意图创作",
            version="1.2.0",
            author="L-Port Team",
            description="将一句话创作意图展开为完整的视觉叙事文本。",
            tags=["蓝图", "发散", "意图理解", "AI绘画", "VB", "VB_生成"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        # LLM 配置下拉选项
        llm_field = IntentDivergenceInput.model_fields["llm_config_id"]
        if llm_field.json_schema_extra:
            llm_field.json_schema_extra["options"] = self.llm_client.get_llm_config_options()
        llm_field.default = self.llm_client.get_default_llm_config_id()

        # VLM 配置下拉选项 (含视觉模型)
        vlm_field = IntentDivergenceInput.model_fields["vlm_config_id"]
        if vlm_field.json_schema_extra:
            vlm_field.json_schema_extra["options"] = self.llm_client.get_vlm_config_options()
        vlm_field.default = self.llm_client.get_default_vlm_config_id()

        return IntentDivergenceInput

    def get_output_schema(self) -> type[BaseModel]:
        return IntentDivergenceOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "user_intent_text": PluginParameterConfig(
                pinnable=True, importance=10, default_pinned=True,
            ),
            "reference_images": PluginParameterConfig(
                pinnable=True, importance=9, default_pinned=True,
            ),
            "user_image_instruction": PluginParameterConfig(
                pinnable=True, importance=8, default_pinned=False,
            ),
            "llm_config_id": PluginParameterConfig(
                pinnable=True, importance=7, default_pinned=False,
            ),
            "vlm_config_id": PluginParameterConfig(
                pinnable=True, importance=6, default_pinned=False,
            ),
            "skill_tier": PluginParameterConfig(
                pinnable=True, importance=2, default_pinned=False, advanced=True,
            ),
            "temperature": PluginParameterConfig(
                pinnable=True, importance=2, default_pinned=False, advanced=True,
            ),
        }

    # ═══════════════════════════════════════════════════════════
    # 核心管线
    # ═══════════════════════════════════════════════════════════

    async def execute(
        self, inputs: Dict[str, Any], context: Dict[str, Any],
    ) -> Dict[str, Any]:
        """执行意图发散核心管线。

        Pipeline (v2.0):
        1. 校验输入
        2. 参考图? → VLM 逐张分析 → 自然语言描述文本
        3. 组装上下文 (用户原话 + 图片描述 + 图片修改指令)
        4. LLM 发散调用 → narrative_text (v2.0 skill)
        5. 叙事质检 (最短长度检查)
        5.5. Self-Eval 闸门 (仅 DEV tier) → 二次 LLM 调用检查可画性
        6. 返回 narrative_text + divergence_report
        """
        import logging as _logging
        _logger = _logging.getLogger(__name__)

        user_intent_text = inputs.get("user_intent_text", "") or ""
        reference_images = inputs.get("reference_images") or []
        user_image_instruction = inputs.get("user_image_instruction", "") or ""
        llm_config_id = inputs.get("llm_config_id", "")
        vlm_config_id = inputs.get("vlm_config_id", "") or llm_config_id
        language = "zh"  # v1.4: 仅中文，已移除 en 支持

        report = {
            "stage": "init",
            "intent_density": None,
            "images_analyzed": 0,
            "image_descriptions": [],
            "divergence_strategy": "auto",
            "errors": [],
        }
        errors: list[str] = []

        # ── Step 1: 校验输入 ──
        has_text = bool(user_intent_text.strip())
        has_images = bool(reference_images)

        if not has_text and not has_images:
            errors.append("user_intent_text 和 reference_images 至少需要一个")
            return self._error_output(errors, report)

        # 参考图已是路径列表（schema 归一，上限 6 张），逐张 VLM 分析
        if has_images:
            reference_images = list(reference_images)[:6]

        # ── Step 2: 判定意图详细度 ──
        text_len = len(user_intent_text.strip()) if has_text else 0
        if text_len <= 30:
            density = "sparse"
        elif text_len <= 80:
            density = "medium"
        else:
            density = "dense"
        report["intent_density"] = density

        # 发散策略: 按意图详细度自动判定
        strategy = {"sparse": "creative", "medium": "balanced", "dense": "conservative"}[density]
        report["divergence_strategy"] = strategy

        _logger.warning(
            "[intent_divergence v1.1] ========== 接收输入 ==========\n"
            "  user_intent(%d chars): %s\n"
            "  images: %d | image_instruction: %s\n"
            "  density: %s | strategy: %s\n"
            "  llm_config_id: %s | vlm_config_id: %s",
            text_len, user_intent_text[:200],
            len(reference_images), user_image_instruction[:100],
            density, strategy,
            llm_config_id, vlm_config_id,
        )

        # ── Step 3: 参考图 VLM 分析 ──
        image_descriptions: list[str] = []

        if has_images:
            report["stage"] = "analyzing_images"
            try:
                vlm_config = self.llm_client.get_llm_config_from_db(vlm_config_id)
            except Exception as e:
                errors.append(f"VLM 配置获取失败: {e}")
                return self._error_output(errors, report)

            _vlm_provider = vlm_config.get("provider", "")
            _force_dim = None
            if _vlm_provider in ("ollama", "lmstudio", "llama"):
                _configured_dim = vlm_config.get("vlm_resize_max_dim")
                _force_dim = _configured_dim if _configured_dim else 1024
            else:
                # 云端 VLM 默认 2048 长边（与 vision_blueprint 同策略）
                _force_dim = 2048

            for idx, img in enumerate(reference_images):
                try:
                    img_base64, img_mime = self.image_processor.encode_image(
                        img,
                        enable_resize=(_force_dim is not None),
                        force_resize_max_dim=_force_dim,
                    )
                    _logger.debug(
                        "[intent_divergence] image[%d] encoded: %d KB, mime=%s",
                        idx, len(img_base64) / 1024, img_mime,
                    )

                    raw_desc, trunc_info, _ = await self.llm_client.call_api(
                        llm_config=vlm_config,
                        system_prompt=_VLM_IMAGE_DESCRIPTION_PROMPT,
                        user_prompt="请描述这张图片的视觉内容。",
                        image_base64=img_base64,
                        image_mime=img_mime,
                        requested_max_tokens=1024,
                        json_mode=False,
                    )

                    if trunc_info:
                        _logger.warning(
                            "[intent_divergence] image[%d] VLM 输出截断: %s", idx, trunc_info["hint"],
                        )

                    desc = raw_desc.strip()
                    if desc:
                        image_descriptions.append(desc)
                        _logger.debug(
                            "[intent_divergence] image[%d] description (%d chars): %s",
                            idx, len(desc), desc[:200],
                        )

                except Exception as e:
                    err_detail = getattr(e, "to_dict", None)
                    msg = f"图片[{idx}]分析失败: {err_detail() if callable(err_detail) else str(e)}"
                    errors.append(msg)
                    _logger.error("[intent_divergence] %s", msg)
                    # 不中断 — 单张失败继续处理其余图片

            report["images_analyzed"] = len(image_descriptions)
            report["image_descriptions"] = image_descriptions
            _logger.warning(
                "[intent_divergence] 图片分析完成: %d/%d 成功",
                len(image_descriptions), len(reference_images),
            )

        # ── Step 4: LLM 发散调用 ──
        report["stage"] = "diverging"

        try:
            llm_config = self.llm_client.get_llm_config_from_db(llm_config_id)
        except Exception as e:
            errors.append(f"LLM 配置获取失败: {e}")
            return self._error_output(errors, report)

        # 弱模型档已退役：发散一律走强模型 skill（DEV v2.0 + Self-Eval 闸门），
        # skill_tier 入参保留只为兼容老管线，值不再参与分档。
        tier = "strong"
        try:
            temperature = max(0.2, min(1.2, float(inputs.get("temperature") or 0.85)))
        except (TypeError, ValueError):
            temperature = 0.85

        # 加载发散 skill — 只用 v2.0
        try:
            _tier_to_skill_v2 = {
                "strong": "LPORT_INTENT_DIVERGENCE_DEV_v2.0",
                "lite": "LPORT_INTENT_DIVERGENCE_LITE_v2.0",
            }
            skill_name = _tier_to_skill_v2.get(tier)

            skill_content = load_skill(skill_name, language, tier=tier)

            if skill_content is None:
                errors.append(f"Skill 文件未找到: v2={skill_name}")
                return self._error_output(errors, report)

            system_prompt = skill_content

        except Exception as e:
            errors.append(f"Skill 加载失败: {e}")
            return self._error_output(errors, report)

        # 组装用户上下文
        context_parts: list[str] = []

        if has_text:
            context_parts.append(f"【用户创作意图】\n{user_intent_text}")

        if image_descriptions:
            for i, desc in enumerate(image_descriptions, 1):
                context_parts.append(f"【参考图 {i} 的视觉描述】\n{desc}")

        if user_image_instruction.strip():
            context_parts.append(
                f"【用户对参考图的修改指令】\n{user_image_instruction.strip()}"
            )

        context_parts.append(
            f"【发散力度】{strategy} "
            + ("— 大胆补充视觉导演层面的细节" if strategy == "creative"
               else "— 严守原意，最小化补充")
        )

        context_parts.append(
            "请将以上所有信息融合，展开为一段完整的全景视觉叙事文本。"
            "只输出叙事文本本身，不要 JSON，不要 Markdown，不要任何前缀说明。"
        )

        user_prompt = "\n\n".join(context_parts)

        report["tier"] = tier
        report["skill"] = skill_name
        report["temperature"] = temperature
        _logger.warning(
            "[intent_divergence] 发散调用 tier=%s skill=%s temp=%.2f | prompt %d chars | images=%d",
            tier, skill_name, temperature, len(user_prompt), len(reference_images),
        )

        # 调用 LLM
        try:
            raw_response, truncation_info, _ = await self.llm_client.call_api(
                llm_config=llm_config,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                requested_max_tokens=DEFAULT_REQUESTED_MAX_TOKENS,
                json_mode=False,  # 输出纯文本叙事
                temperature=temperature,
            )

            if truncation_info:
                errors.append(truncation_info["hint"])
                return self._error_output(errors, report)

        except Exception as e:
            err_detail = getattr(e, "to_dict", None)
            errors.append(
                f"LLM 调用失败: {err_detail() if callable(err_detail) else str(e)}"
            )
            return self._error_output(errors, report)

        narrative_text = raw_response.strip()

        # ── Step 5: 叙事质检 ──
        report["stage"] = "quality_check"
        report["narrative_length"] = len(narrative_text)

        if len(narrative_text) < 20:
            _logger.error(
                "[intent_divergence] 叙事过短 (%d chars), raw: %s",
                len(narrative_text), raw_response[:300],
            )
            errors.append(
                f"模型返回的叙事文本过短 ({len(narrative_text)} 字符)。"
                "可能原因: (1) 模型能力不足 (2) 输入过于抽象。"
                "建议: 补充意图细节或切换更强模型。"
            )
            return self._error_output(errors, report)

        # ── Step 5.5: Self-Eval 闸门 (仅 DEV tier) ──
        if tier == "strong":
            report["stage"] = "self_eval"
            try:
                self_eval_skill = load_skill(
                    "LPORT_INTENT_DIVERGENCE_SELF_EVAL_v2.0", language, tier=tier,
                )
                if self_eval_skill is not None:
                    _logger.debug("[intent_divergence] Running self-eval gate (DEV tier)")

                    self_eval_user_prompt = (
                        f"原始叙事:\n{narrative_text}\n\n"
                        "请逐句检查并修正。只输出修正后的叙事文本，纯文本，无解释。"
                    )

                    patched_response, se_trunc, _ = await self.llm_client.call_api(
                        llm_config=llm_config,
                        system_prompt=self_eval_skill,
                        user_prompt=self_eval_user_prompt,
                        requested_max_tokens=DEFAULT_REQUESTED_MAX_TOKENS,
                        json_mode=False,
                    )

                    if se_trunc:
                        _logger.warning(
                            "[intent_divergence] Self-eval 输出截断: %s", se_trunc["hint"],
                        )
                        # Self-eval 截断不阻塞——使用原始叙事

                    patched = (patched_response or "").strip()
                    if patched and len(patched) >= 20:
                        _logger.debug(
                            "[intent_divergence] Self-eval applied: %d → %d chars",
                            len(narrative_text), len(patched),
                        )
                        narrative_text = patched
                        report["self_eval_applied"] = True
                    else:
                        _logger.debug(
                            "[intent_divergence] Self-eval returned too short (%d chars), keeping original",
                            len(patched),
                        )
                        report["self_eval_applied"] = False
                else:
                    _logger.debug(
                        "[intent_divergence] Self-eval skill not found, skipping gate"
                    )
                    report["self_eval_skipped"] = True
            except Exception as se:
                _logger.warning(
                    "[intent_divergence] Self-eval failed (non-fatal): %s", se,
                )
                report["self_eval_error"] = str(se)
                # Self-eval 失败不阻塞——使用原始叙事

        # ── Step 6: 返回 ──
        report["stage"] = "done"
        report["errors"] = errors  # 合并 VLM 等非致命错误
        _logger.warning(
            "[intent_divergence v2.0] ========== 输出结果 ==========\n"
            "  narrative_text: %d chars | images_analyzed: %d | strategy: %s | tier: %s\n"
            "  self_eval: %s\n"
            "  narrative preview: %s",
            len(narrative_text), report["images_analyzed"],
            report["divergence_strategy"], tier,
            report.get("self_eval_applied", report.get("self_eval_skipped", "N/A")),
            narrative_text[:200],
        )

        return {
            "narrative_text": narrative_text,
            "divergence_report": report,
        }

    def _error_output(
        self, errors: list[str], report: Dict[str, Any],
    ) -> Dict[str, Any]:
        """构造错误时的占位输出。"""
        report["stage"] = "error"
        report["errors"] = errors
        return {
            "narrative_text": "",
            "divergence_report": report,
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
        plugin = IntentDivergencePlugin()
        result = asyncio.run(plugin.execute(inputs, {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
