# backend/app/services/ai/copilot/parameter_mapper.py
"""
ParameterMapper - 参数映射器

职责:
- 将翻译结果（语义层）映射到 exposed_params 坐标（工程层）
- 这是唯一允许语义层接触工程坐标的组件
- 完全基于 semantic_role 反射，不读取 class_type
"""

from typing import Dict, Any, List
from src.utils.logger import global_logger


class ParameterMapper:
    """参数映射器 - 语义层到工程层的桥梁"""

    @classmethod
    def map(
        cls,
        translation_result: Dict[str, Any],
        exposed_params: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        将翻译结果映射到模板参数

        Args:
            translation_result: Translator 输出，包含 positive_prompt, negative_prompt, parameters
            exposed_params: Scanner 产出的坐标映射表

        Returns:
            {param_key: value} 字典，可直接传给 TemplateEngine
        """
        params = {}

        # 构建 semantic_role 索引
        role_index = cls._build_role_index(exposed_params)

        # 1. 映射正向提示词
        positive_prompt = translation_result.get("positive_prompt", "")
        if positive_prompt:
            positive_slots = role_index.get("positive_prompt_slot", [])
            for slot in positive_slots:
                params[slot["key"]] = positive_prompt
                global_logger.info(f"📍 [ParameterMapper] 映射正向提示词 -> {slot['key']}")

        # 2. 映射负向提示词
        negative_prompt = translation_result.get("negative_prompt", "")
        if negative_prompt:
            negative_slots = role_index.get("negative_prompt_slot", [])
            for slot in negative_slots:
                params[slot["key"]] = negative_prompt
                global_logger.info(f"📍 [ParameterMapper] 映射负向提示词 -> {slot['key']}")

        # 3. 映射推荐参数
        recommended = translation_result.get("parameters", {})

        # CFG Scale
        if "cfg_scale" in recommended:
            cfg_slots = role_index.get("cfg_slot", [])
            for slot in cfg_slots:
                params[slot["key"]] = recommended["cfg_scale"]
                global_logger.info(f"📍 [ParameterMapper] 映射 CFG -> {slot['key']} = {recommended['cfg_scale']}")

        # Steps
        if "steps" in recommended:
            steps_slots = role_index.get("steps_slot", [])
            for slot in steps_slots:
                params[slot["key"]] = recommended["steps"]
                global_logger.info(f"📍 [ParameterMapper] 映射 Steps -> {slot['key']} = {recommended['steps']}")

        # Sampler
        if "sampler" in recommended:
            sampler_slots = role_index.get("sampler_slot", [])
            for slot in sampler_slots:
                params[slot["key"]] = recommended["sampler"]
                global_logger.info(f"📍 [ParameterMapper] 映射 Sampler -> {slot['key']} = {recommended['sampler']}")

        # Scheduler
        if "scheduler" in recommended:
            scheduler_slots = role_index.get("scheduler_slot", [])
            for slot in scheduler_slots:
                params[slot["key"]] = recommended["scheduler"]
                global_logger.info(f"📍 [ParameterMapper] 映射 Scheduler -> {slot['key']} = {recommended['scheduler']}")

        # Seed (0 表示随机，ComfyUI KSampler seed 范围 0~2^64-1)
        seed_slots = role_index.get("seed_slot", [])
        for slot in seed_slots:
            seed_val = recommended.get("seed", 0)
            if seed_val is None or seed_val < 0:
                seed_val = 0
            params[slot["key"]] = seed_val
            global_logger.info(f"📍 [ParameterMapper] 映射 Seed -> {slot['key']} = {params[slot['key']]}")

        # Denoise
        if "denoise" in recommended:
            denoise_slots = role_index.get("denoise_slot", [])
            for slot in denoise_slots:
                params[slot["key"]] = recommended["denoise"]
                global_logger.info(f"📍 [ParameterMapper] 映射 Denoise -> {slot['key']} = {recommended['denoise']}")

        global_logger.info(f"✅ [ParameterMapper] 映射完成，共 {len(params)} 个参数")
        return params

    @classmethod
    def _build_role_index(cls, exposed_params: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """
        构建 semantic_role 索引

        Returns:
            {semantic_role: [param1, param2, ...]}
        """
        index = {}
        for param in exposed_params:
            role = param.get("semantic_role")
            if role and role != "unknown":
                if role not in index:
                    index[role] = []
                index[role].append(param)

        return index
