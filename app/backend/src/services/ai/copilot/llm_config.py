# backend/app/services/ai/copilot/llm_config.py
"""
LLMConfigManager - LLM 参数配置管理

职责:
- 统一管理各阶段 LLM 调用参数（temperature, top_p, frequency_penalty 等）
- 提供参数调优的中心化配置
- 支持 A/B 测试和参数实验
"""

from typing import Dict, Any
from dataclasses import dataclass


@dataclass
class LLMStageConfig:
    """单个阶段的 LLM 配置"""
    temperature: float
    top_p: float = 1.0
    frequency_penalty: float = 0.0
    presence_penalty: float = 0.0
    max_retries: int = 2
    request_timeout: int = 90
    reasoning: str = ""


class LLMConfigManager:
    """LLM 参数配置管理器"""

    # 各阶段配置
    CONFIGS = {
        "harvest": LLMStageConfig(
            temperature=0.7,
            max_retries=2,
            reasoning="采集阶段：中等温度，保持稳定性"
        ),
        "expand": LLMStageConfig(
            temperature=0.9,
            top_p=0.95,
            frequency_penalty=0.3,
            presence_penalty=0.2,
            max_retries=2,
            reasoning="扩展阶段：高温度增加创意多样性，惩罚重复词汇"
        ),
        "refine": LLMStageConfig(
            temperature=0.7,
            max_retries=2,
            reasoning="精修阶段：中等温度，平衡创意与稳定"
        ),
        "ideation": LLMStageConfig(
            temperature=0.9,
            top_p=0.95,
            frequency_penalty=0.3,
            presence_penalty=0.2,
            max_retries=2,
            reasoning="灵感发散阶段：高温度生成差异化变体"
        ),
        "translate_stage2": LLMStageConfig(
            temperature=0.4,
            max_retries=2,
            reasoning="Stage 2 翻译：低温度保证 tags 准确性"
        ),
        "rewrite_stage3": LLMStageConfig(
            temperature=0.3,
            max_retries=2,
            reasoning="Stage 3 重编排：极低温度保证种子 tags 忠实度"
        ),
        "clarify": LLMStageConfig(
            temperature=0.7,
            max_retries=2,
            reasoning="澄清阶段：中等温度生成自然问题"
        ),
        "summarize": LLMStageConfig(
            temperature=0.5,
            max_retries=2,
            reasoning="总结阶段：较低温度保证摘要准确性"
        ),
        "param_suggest": LLMStageConfig(
            temperature=0.4,
            max_retries=2,
            request_timeout=180,
            reasoning="参数建议阶段：低温度保证建议准确性和一致性，长超时应对大 prompt"
        ),
    }

    @classmethod
    def get_config(cls, stage: str) -> LLMStageConfig:
        """获取指定阶段的配置"""
        if stage not in cls.CONFIGS:
            raise ValueError(f"Unknown stage: {stage}. Available: {list(cls.CONFIGS.keys())}")
        return cls.CONFIGS[stage]

    @classmethod
    def get_params(cls, stage: str) -> Dict[str, Any]:
        """获取指定阶段的参数字典（用于传递给 LLMService）"""
        config = cls.get_config(stage)
        return {
            "temperature": config.temperature,
            "top_p": config.top_p,
            "frequency_penalty": config.frequency_penalty,
            "presence_penalty": config.presence_penalty,
            "max_retries": config.max_retries,
            "request_timeout": config.request_timeout,
        }

    @classmethod
    def list_all_configs(cls) -> Dict[str, LLMStageConfig]:
        """列出所有配置（用于调试和文档生成）"""
        return cls.CONFIGS.copy()
