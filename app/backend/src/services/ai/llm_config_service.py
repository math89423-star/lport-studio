# backend/app/services/ai/llm_config_service.py
# LLM 配置服务 — 替代 api/settings/settings_llm.py 中的裸 Model.query

from typing import List, Optional
from src.core.extensions import db
from src.models.config_model import LLMConfig

# ── VLM 提供商白名单 (支持视觉理解 / image_url 输入) ──
# 权威定义 — settings_vlm/settings_llm/llm_service 均从此处引用
# opencode 为双用: 文本走 /responses//messages, 有图强制 /chat/completions (见插件 llm_client),
# 故同时出现在 LLM 与 VLM 列表, 激活归 VLM 云端组, 显式 llm_id 选择不受分组影响。
VLM_PROVIDERS = {'gpt4v', 'claude', 'gemini', 'nano_banana', 'llama', 'opencode'}
# 双用提供商: 同时出现在 LLM 与 VLM 列表 (本地组天然双见, 此处补云端双用)
DUAL_PROVIDERS = {'opencode'}
LOCAL_PROVIDERS = {'llama', 'ollama'}

# ── reasoning effort 档位 (唯一定义，后端 settings 与插件 llm_client 共用) ──
# OpenAI Responses 系 effort 五档；跟 LLM 配置走（per-config），null=不传走网关默认。
REASONING_EFFORT_LEVELS = ("minimal", "low", "medium", "high", "xhigh")


def normalize_reasoning_effort(value) -> str | None:
    """归一化 effort 档位：五档内（大小写/首尾空格容忍）返回小写，其余一律 None。"""
    if isinstance(value, str) and value.strip().lower() in REASONING_EFFORT_LEVELS:
        return value.strip().lower()
    return None


class LLMConfigService:
    """LLMConfig CRUD + 激活管理"""

    @staticmethod
    def list_all() -> List[LLMConfig]:
        return LLMConfig.query.all()

    @staticmethod
    def get_by_id(config_id: int) -> Optional[LLMConfig]:
        return db.session.get(LLMConfig, config_id)

    @staticmethod
    def create(config: LLMConfig) -> None:
        db.session.add(config)

    @staticmethod
    def delete(config: LLMConfig) -> None:
        db.session.delete(config)

    @staticmethod
    def save() -> None:
        db.session.commit()

    @staticmethod
    def rollback() -> None:
        db.session.rollback()

    @staticmethod
    def activate(config: LLMConfig) -> None:
        """激活指定配置，同组（本地 / VLM云端 / LLM云端）其余取消激活。

        分组规则 (三级, 互不干扰):
          1. 本地组 (ollama / llama) — 自己一组
          2. VLM 云端组 (provider in VLM_PROVIDERS) — 独立于 LLM 云端组
          3. LLM 云端组 (其余 provider) — 独立于 VLM 云端组
        """
        provider = (config.provider or '').lower()
        is_local = provider in LOCAL_PROVIDERS
        is_vlm = provider in VLM_PROVIDERS

        for c in LLMConfig.query.all():
            c_provider = (c.provider or '').lower()
            c_is_local = c_provider in LOCAL_PROVIDERS
            c_is_vlm = c_provider in VLM_PROVIDERS

            # 三级分组互不干扰:
            #   本地组 (llama/ollama) — 同组互斥，不影响云端组
            #   VLM 云端组 (gpt4v/claude/gemini/nano_banana) — 同组互斥，不影响本地组
            #   LLM 云端组 (其余) — 同组互斥，不影响其他两组
            if is_local:
                same_group = c_is_local
            elif is_vlm:
                same_group = c_is_vlm and not c_is_local
            else:
                same_group = not c_is_local and not c_is_vlm

            if same_group:
                c.is_active = False
        config.is_active = True

    @staticmethod
    def deactivate(config: LLMConfig) -> None:
        """取消激活指定配置。"""
        config.is_active = False

    @staticmethod
    def get_active_vlm_config() -> Optional[LLMConfig]:
        """获取当前激活的 VLM 配置 (provider in VLM_PROVIDERS + is_active=True)。"""
        return LLMConfig.query.filter(
            LLMConfig.is_active == True,
            LLMConfig.provider.in_(VLM_PROVIDERS),
        ).first()

    @staticmethod
    def get_active() -> Optional[LLMConfig]:
        """获取当前激活配置（不限 provider；多行激活时旧行为取首行）。"""
        return LLMConfig.query.filter_by(is_active=True).first()
