# app/services/param_schema_service.py
# 参数面单服务层

import json
from typing import Optional, List
from src.models.param_schema import ParamSchema
from src.core.extensions import db
from src.utils.logger import global_logger


class ParamSchemaService:
    """
    参数面单服务层

    职责：
    1. 动态获取引擎的参数面单（替代前端硬编码）
    2. 创建内置参数面单（系统初始化时调用）
    3. CRUD 操作
    """

    @staticmethod
    def get_schema_for_engine(engine_type: str, category: str = None) -> Optional[ParamSchema]:
        """
        动态获取引擎的参数面单

        示例：
        - get_schema_for_engine('cloud', 'txt2img') → 云端文生图参数面单
        - get_schema_for_engine('comfyui', 'txt2img') → ComfyUI 文生图参数面单

        Args:
            engine_type: 引擎类型 ('comfyui' | 'cloud' | ...)
            category: 可选分类 ('txt2img' | 'img2img' | 'inpaint')

        Returns:
            ParamSchema 或 None
        """
        query = ParamSchema.query.filter_by(
            engine_type=engine_type,
            is_published=True
        )

        if category:
            query = query.filter_by(category=category)

        # 按使用次数降序，返回最常用的
        return query.order_by(ParamSchema.usage_count.desc()).first()

    @staticmethod
    def get_by_id(schema_id: str) -> Optional[ParamSchema]:
        """根据 ID 获取参数面单"""
        return db.session.get(ParamSchema, schema_id)

    @staticmethod
    def list_schemas(
        engine_type: str = None,
        category: str = None,
        is_builtin: bool = None,
        is_published: bool = None
    ) -> List[ParamSchema]:
        """
        列出参数面单

        Args:
            engine_type: 可选，按引擎类型过滤
            category: 可选，按分类过滤
            is_builtin: 可选，是否内置
            is_published: 可选，是否发布

        Returns:
            ParamSchema 列表
        """
        query = ParamSchema.query

        if engine_type:
            query = query.filter_by(engine_type=engine_type)
        if category:
            query = query.filter_by(category=category)
        if is_builtin is not None:
            query = query.filter_by(is_builtin=is_builtin)
        if is_published is not None:
            query = query.filter_by(is_published=is_published)

        return query.order_by(ParamSchema.created_at.desc()).all()

    @staticmethod
    def create_schema(
        name: str,
        fields: list,
        workflow_template_id: str = None,
        is_default: bool = False,
        engine_type: str = 'comfyui',
        provider: str = None,
        description: str = None,
        version: str = '1.0.0',
        category: str = None,
        is_builtin: bool = False,
        is_published: bool = False
    ) -> ParamSchema:
        """
        创建参数面单

        Args:
            name: 参数面单名称
            fields: 参数字段列表
            workflow_template_id: 归属的工作流模板 ID（必填，除非 is_builtin）
            is_default: 是否为该模板的默认参数面单
            engine_type: 引擎类型（comfyui / cloud / ...）
            provider: cloud 引擎下的 provider（gpt_image / flux / gemini / ...）
        """
        schema = ParamSchema(
            name=name,
            description=description,
            version=version,
            engine_type=engine_type,
            provider=provider,
            workflow_template_id=workflow_template_id,
            is_default=is_default,
            fields=json.dumps(fields, ensure_ascii=False),
            category=category,
            is_builtin=is_builtin,
            is_published=is_published
        )

        db.session.add(schema)
        db.session.commit()

        global_logger.info(f"✅ 创建参数面单: {name} (ID: {schema.id})")
        return schema

    @staticmethod
    def update_schema(
        schema_id: str,
        name: str = None,
        description: str = None,
        is_published: bool = None
    ) -> Optional[ParamSchema]:
        """
        更新参数面单（仅元数据，fields 不可变）

        Args:
            schema_id: 参数面单 ID
            name: 新名称
            description: 新描述
            is_published: 是否发布

        Returns:
            更新后的 ParamSchema 或 None
        """
        schema = db.session.get(ParamSchema, schema_id)
        if not schema:
            return None

        if name is not None:
            schema.name = name
        if description is not None:
            schema.description = description
        if is_published is not None:
            schema.is_published = is_published

        db.session.commit()
        global_logger.info(f"✅ 更新参数面单: {schema.name} (ID: {schema_id})")
        return schema

    @staticmethod
    def delete_schema(schema_id: str) -> bool:
        """
        删除参数面单

        Args:
            schema_id: 参数面单 ID

        Returns:
            是否删除成功
        """
        schema = db.session.get(ParamSchema, schema_id)
        if not schema:
            return False

        db.session.delete(schema)
        db.session.commit()

        global_logger.info(f"🗑️ 删除参数面单: {schema.name} (ID: {schema_id})")
        return True

    @staticmethod
    def update_schema_fields(schema_id: str, fields: list) -> Optional[ParamSchema]:
        """更新参数面单的 fields"""
        schema = db.session.get(ParamSchema, schema_id)
        if not schema:
            return None
        schema.fields = json.dumps(fields, ensure_ascii=False)
        db.session.commit()
        global_logger.info(f"✅ 更新参数面单 fields: {schema.name} (ID: {schema_id})")
        return schema

    @staticmethod
    def set_default(schema_id: str) -> Optional[ParamSchema]:
        """将指定面单设为默认，同模板下其他面单取消默认"""
        schema = db.session.get(ParamSchema, schema_id)
        if not schema:
            return None
        ParamSchema.query.filter_by(
            workflow_template_id=schema.workflow_template_id
        ).update({'is_default': False})
        schema.is_default = True
        db.session.commit()
        return schema

    @staticmethod
    def list_by_template(template_id: str) -> List[ParamSchema]:
        """列出某个模板的所有参数面单"""
        return ParamSchema.query.filter_by(
            workflow_template_id=template_id
        ).order_by(ParamSchema.is_default.desc(), ParamSchema.created_at).all()

    @staticmethod
    def create_builtin_schemas():
        """兼容旧启动钩子；不再播种任何参数面单。"""
        global_logger.info("📭 内置参数面单播种已关闭：参数面单库保持空白")
