# backend/app/services/ai/asset_pack_resolver.py

from typing import List, Dict, Optional, Any
from src.models.copilot_models import AssetMetadataRecord
from src.core.extensions import db
from src.utils.logger import global_logger
import json


class CompatibilityError(ValueError):
    """架构不兼容错误 — 硬阻断生成, 携带指向性操作建议."""
    pass


class AssetPackResolver:
    """
    资产包解析器

    提供统一的资产查询接口，是 Copilot v2.0 做资产感知路由的基石。

    核心功能：
    1. 根据 filename 查询资产元数据
    2. 根据 semantic_role 筛选资产（character/style/detail）
    3. 根据 architecture_family 筛选资产（sdxl/pony/illustrious）
    4. 批量查询和缓存优化
    """

    @staticmethod
    def get_by_filename(filename: str) -> Optional[Dict[str, Any]]:
        """
        根据文件名查询资产元数据

        Args:
            filename: 资产文件名（如 "raiden_shogun_v2.safetensors"）

        Returns:
            资产元数据字典，如果不存在返回 None
        """
        record = AssetMetadataRecord.query.filter_by(
            filename=filename,
            is_enabled=True
        ).first()

        if not record:
            global_logger.debug(f"🔍 [AssetPackResolver] 资产未找到: {filename}")
            return None

        return record.to_dict()

    @staticmethod
    def get_by_role(role: str, architecture_family: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        根据语义角色查询资产列表

        Args:
            role: 语义角色（base/character/style/detail/concept/pose/clothing/effect/fix）
            architecture_family: 可选的架构家族筛选（sdxl/pony/illustrious/sd15/flux）

        Returns:
            资产元数据列表
        """
        query = AssetMetadataRecord.query.filter_by(
            semantic_role=role,
            is_enabled=True
        )

        if architecture_family:
            query = query.filter_by(architecture_family=architecture_family)

        records = query.order_by(AssetMetadataRecord.usage_count.desc()).all()

        global_logger.debug(
            f"🔍 [AssetPackResolver] 查询 role={role}, family={architecture_family}, "
            f"找到 {len(records)} 个资产"
        )

        return [record.to_dict() for record in records]

    @staticmethod
    def get_by_architecture(architecture_family: str) -> List[Dict[str, Any]]:
        """
        根据架构家族查询所有资产

        Args:
            architecture_family: 架构家族（sdxl/pony/illustrious/sd15/flux）

        Returns:
            资产元数据列表
        """
        records = AssetMetadataRecord.query.filter_by(
            architecture_family=architecture_family,
            is_enabled=True
        ).order_by(AssetMetadataRecord.usage_count.desc()).all()

        global_logger.debug(
            f"🔍 [AssetPackResolver] 查询 family={architecture_family}, "
            f"找到 {len(records)} 个资产"
        )

        return [record.to_dict() for record in records]

    @staticmethod
    def get_batch(filenames: List[str]) -> Dict[str, Optional[Dict[str, Any]]]:
        """
        批量查询资产元数据

        Args:
            filenames: 文件名列表

        Returns:
            {filename: metadata} 字典，不存在的资产值为 None
        """
        records = AssetMetadataRecord.query.filter(
            AssetMetadataRecord.filename.in_(filenames),
            AssetMetadataRecord.is_enabled == True
        ).all()

        result = {filename: None for filename in filenames}
        for record in records:
            result[record.filename] = record.to_dict()

        found_count = sum(1 for v in result.values() if v is not None)
        global_logger.debug(
            f"🔍 [AssetPackResolver] 批量查询 {len(filenames)} 个资产, "
            f"找到 {found_count} 个"
        )

        return result

    @staticmethod
    def resolve_asset_pack(
        base_model: Optional[str] = None,
        character_loras: Optional[List[str]] = None,
        style_loras: Optional[List[str]] = None,
        detail_loras: Optional[List[str]] = None,
        other_loras: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        解析完整的 AssetPack

        这是 Copilot v2.0 的核心方法，将用户的资产清单转换为结构化的 AssetPack 对象。

        Args:
            base_model: 基础模型文件名
            character_loras: 角色 LoRA 文件名列表
            style_loras: 风格 LoRA 文件名列表
            detail_loras: 细节 LoRA 文件名列表
            other_loras: 其他 LoRA 文件名列表

        Returns:
            AssetPack 字典，包含所有资产的完整元数据
        """
        asset_pack = {
            "base_model": None,
            "character_loras": [],
            "style_loras": [],
            "detail_loras": [],
            "other_loras": [],
            "cloud_engines": []  # v1 暂不实装
        }

        # 解析 base_model
        if base_model:
            base_metadata = AssetPackResolver.get_by_filename(base_model)
            if base_metadata:
                asset_pack["base_model"] = {
                    "filename": base_model,
                    "metadata": base_metadata
                }
            else:
                global_logger.warning(f"⚠️ [AssetPackResolver] 基础模型未找到元数据: {base_model}")
                asset_pack["base_model"] = {
                    "filename": base_model,
                    "metadata": None
                }

        # 解析各类 LoRA
        for lora_list, lora_type in [
            (character_loras, "character_loras"),
            (style_loras, "style_loras"),
            (detail_loras, "detail_loras"),
            (other_loras, "other_loras")
        ]:
            if lora_list:
                for lora_filename in lora_list:
                    lora_metadata = AssetPackResolver.get_by_filename(lora_filename)
                    if lora_metadata:
                        asset_pack[lora_type].append({
                            "filename": lora_filename,
                            "metadata": lora_metadata
                        })
                    else:
                        global_logger.warning(
                            f"⚠️ [AssetPackResolver] LoRA 未找到元数据: {lora_filename}"
                        )
                        asset_pack[lora_type].append({
                            "filename": lora_filename,
                            "metadata": None
                        })

        global_logger.info(
            f"🎯 [AssetPackResolver] AssetPack 解析完成: "
            f"base={1 if base_model else 0}, "
            f"character={len(asset_pack['character_loras'])}, "
            f"style={len(asset_pack['style_loras'])}, "
            f"detail={len(asset_pack['detail_loras'])}, "
            f"other={len(asset_pack['other_loras'])}"
        )

        # 兼容性检查 (硬阻断)
        AssetPackResolver.validate_compatibility(asset_pack)

        return asset_pack

    # ── 架构兼容组 (与前端 modelFamilies.ts 的 FAMILY_COMPAT_GROUPS 保持同步) ──
    _ARCH_COMPAT_GROUPS: list[set[str]] = [
        {'sd15'},
        {'sd2'},
        {'stable_cascade'},
        {'sdxl', 'pony', 'illustrious', 'noobai', 'animagine'},
        {'sd3'},
        {'sd35'},
        {'flux1_dev', 'flux1_schnell'},
        {'flux1_pro'},
        {'flux1_krea'},
        {'flux1_kontext'},
        {'flux1_fill'},
        {'flux1_redux'},
        {'flux1_canny_depth'},
        {'flux2_dev', 'flux2_pro', 'flux2_max', 'flux2_flex'},
        {'flux2_klein_9b'},
        {'flux2_klein_4b'},
        {'anima'},
        {'qwen_image'},
        {'hidream'},
        {'hunyuan_image'},
        {'kolors'},
        {'pixart'},
        {'playground'},
    ]

    @staticmethod
    def _check_compatibility(asset_pack: Dict[str, Any]) -> list[str]:
        """检查 checkpoint ↔ LoRA 架构兼容性, 返回预警消息列表 (空=无问题).

        软预警: 仅返回警告文本, 不阻断提交.
        无元数据时跳过检查 (不误报).

        已废弃: 请使用 validate_compatibility() 做硬阻断.
        """
        try:
            AssetPackResolver.validate_compatibility(asset_pack)
        except CompatibilityError as e:
            return [str(e)]
        return []

    @staticmethod
    def validate_compatibility(asset_pack: Dict[str, Any]) -> None:
        """硬阻断兼容性检查 — 不兼容时抛出 CompatibilityError.

        与 _check_compatibility 共享同一套判定逻辑, 但改为抛异常而非返回警告列表.
        异常消息包含 2 个指向性操作建议, 直接返回给用户.

        Raises:
            CompatibilityError: 存在不兼容的 LoRA ↔ checkpoint 组合
        """
        base = asset_pack.get("base_model", {})
        base_meta = (base or {}).get("metadata") if base else None
        if not base_meta:
            return  # 无法判定, 不误报

        base_family = base_meta.get("architecture_family", "")
        if not base_family:
            return
        base_display = base_meta.get("display_name", "") or asset_pack.get("base_model", {}).get("filename", "?")

        # 收集所有 LoRA
        all_loras: list[tuple[str, str, dict]] = []
        for lora_type in ("character_loras", "style_loras", "detail_loras", "other_loras"):
            for lora_entry in asset_pack.get(lora_type, []) or []:
                lora_meta = lora_entry.get("metadata")
                if lora_meta:
                    all_loras.append((lora_type, lora_entry["filename"], lora_meta))

        for lora_type, lora_filename, lora_meta in all_loras:
            lora_family = lora_meta.get("architecture_family", "")
            if not lora_family:
                continue

            # 同族 → 兼容
            if lora_family == base_family:
                continue

            # 检查 compatible_with 列表
            compat_list = lora_meta.get("compatible_with", []) or []
            if base_family in compat_list:
                continue

            # 检查是否在同一兼容组
            base_group = AssetPackResolver._find_compat_group(base_family)
            lora_group = AssetPackResolver._find_compat_group(lora_family)
            if base_group is not None and base_group == lora_group:
                continue

            # ── 不兼容 → 硬阻断, 抛异常 ──
            lora_display = lora_meta.get("display_name", "") or lora_filename
            compat_suggestions = AssetPackResolver._compat_suggestions(base_family)
            msg = (
                f"⚠️ LoRA '{lora_display}' ({lora_family}) 与当前模型 "
                f"'{base_display}' ({base_family}) 不兼容。\n\n"
                f"建议：\n"
                f"1. 切换到 {compat_suggestions} 系 checkpoint\n"
                f"2. 或在模版中卸下该 LoRA 后重试"
            )
            raise CompatibilityError(msg)

    @staticmethod
    def _compat_suggestions(base_family: str) -> str:
        """根据 checkpoint 架构族, 返回兼容的 LoRA 架构族建议."""
        group = AssetPackResolver._find_compat_group(base_family)
        if group is None:
            return "兼容"
        families = sorted(AssetPackResolver._ARCH_COMPAT_GROUPS[group])
        return " / ".join(families)

    @staticmethod
    def _find_compat_group(family: str) -> Optional[int]:
        """查找架构族的兼容组索引, 不在任何组返回 None."""
        for i, group in enumerate(AssetPackResolver._ARCH_COMPAT_GROUPS):
            if family in group:
                return i
        return None

    @staticmethod
    def get_all_enabled_assets(asset_type: Optional[str] = None, require_metadata: bool = False) -> List[Dict[str, Any]]:
        """
        获取所有启用的资产

        Args:
            asset_type: 可选的资产类型筛选（checkpoint/lora/controlnet/vae）
            require_metadata: 为 True 时仅返回已填写核心元数据（architecture_family）
                              的资产，用于 LLM 决策场景，避免缺少元数据的模型污染 LLM 上下文

        Returns:
            资产元数据列表
        """
        query = AssetMetadataRecord.query.filter_by(is_enabled=True)

        if asset_type:
            query = query.filter_by(asset_type=asset_type)

        if require_metadata:
            query = query.filter(
                AssetMetadataRecord.architecture_family.isnot(None),
                AssetMetadataRecord.architecture_family != '',
            )

        # 确定性排序: by asset_type → by id (杜绝 usage_count 波动导致缓存 miss)
        records = query.order_by(
            AssetMetadataRecord.asset_type,
            AssetMetadataRecord.id,
        ).all()

        global_logger.debug(
            f"🔍 [AssetPackResolver] 查询所有启用资产 (type={asset_type}, require_metadata={require_metadata}), "
            f"找到 {len(records)} 个"
        )

        return [record.to_dict() for record in records]

    @staticmethod
    def search_assets(
        keyword: Optional[str] = None,
        asset_type: Optional[str] = None,
        semantic_role: Optional[str] = None,
        architecture_family: Optional[str] = None,
        min_rating: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        高级搜索资产

        Args:
            keyword: 关键词（搜索 filename 和 display_name）
            asset_type: 资产类型
            semantic_role: 语义角色
            architecture_family: 架构家族
            min_rating: 最低评分

        Returns:
            资产元数据列表
        """
        query = AssetMetadataRecord.query.filter_by(is_enabled=True)

        if keyword:
            keyword_pattern = f"%{keyword}%"
            query = query.filter(
                db.or_(
                    AssetMetadataRecord.filename.like(keyword_pattern),
                    AssetMetadataRecord.metadata_json.like(keyword_pattern)
                )
            )

        if asset_type:
            query = query.filter_by(asset_type=asset_type)

        if semantic_role:
            query = query.filter_by(semantic_role=semantic_role)

        if architecture_family:
            query = query.filter_by(architecture_family=architecture_family)

        if min_rating is not None:
            query = query.filter(AssetMetadataRecord.user_rating >= min_rating)

        records = query.order_by(AssetMetadataRecord.usage_count.desc()).all()

        global_logger.debug(
            f"🔍 [AssetPackResolver] 高级搜索: keyword={keyword}, type={asset_type}, "
            f"role={semantic_role}, family={architecture_family}, min_rating={min_rating}, "
            f"找到 {len(records)} 个资产"
        )

        return [record.to_dict() for record in records]
