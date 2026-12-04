# tests/test_workflow_entity.py
"""Workflow 实体单元测试"""

import pytest
from datetime import datetime, timezone
from src.domain.workflow.entities.workflow_template import WorkflowTemplate, ParamSchema
from src.domain.workflow.value_objects.workflow_mode import EngineScope, MediaType, TaskType
from src.domain.workflow.value_objects.exposed_param import ExposedParam, InjectTarget


class TestWorkflowTemplate:
    """WorkflowTemplate 实体测试"""

    def test_create_workflow_template(self):
        """测试创建工作流模板"""
        template = WorkflowTemplate(
            id="test-template-1",
            name="测试模板",
            description="这是一个测试模板",
            icon="⚙️",
            engine_scope=EngineScope.LOCAL,
            media_type=MediaType.IMAGE,
            task_type=TaskType.TXT2IMG,
            schema_version="v2.0",
            target_engine="comfyui",
            api_workflow={"1": {"inputs": {}, "class_type": "KSampler"}},
            frontend_workflow=None,
            topological_order=None,
            requires_image=False,
            min_vram_mb=4000,
            estimated_time_sec=30,
            is_published=False,
            is_draft=True,
            sort_order=0,
            is_builtin=False,
            model_family=None,
            thumbnail=None,
        )

        assert template.id == "test-template-1"
        assert template.name == "测试模板"
        assert template.engine_scope == EngineScope.LOCAL
        assert template.success_rate == 0.0

    def test_workflow_template_validation(self):
        """测试工作流模板验证"""
        # 测试名称为空
        with pytest.raises(ValueError, match="模板名称不能为空"):
            WorkflowTemplate(
                id="test-1",
                name="",
                description=None,
                icon="⚙️",
                engine_scope=EngineScope.LOCAL,
                media_type=MediaType.IMAGE,
                task_type=TaskType.TXT2IMG,
                schema_version="v2.0",
                target_engine="comfyui",
                api_workflow={},
                frontend_workflow=None,
                topological_order=None,
                requires_image=False,
                min_vram_mb=4000,
                estimated_time_sec=30,
                is_published=False,
                is_draft=True,
                sort_order=0,
                is_builtin=False,
                model_family=None,
                thumbnail=None,
            )

    def test_success_rate_calculation(self):
        """测试成功率计算"""
        template = WorkflowTemplate(
            id="test-1",
            name="测试",
            description=None,
            icon="⚙️",
            engine_scope=EngineScope.LOCAL,
            media_type=MediaType.IMAGE,
            task_type=TaskType.TXT2IMG,
            schema_version="v2.0",
            target_engine="comfyui",
            api_workflow={"1": {}},
            frontend_workflow=None,
            topological_order=None,
            requires_image=False,
            min_vram_mb=4000,
            estimated_time_sec=30,
            is_published=False,
            is_draft=True,
            sort_order=0,
            is_builtin=False,
            model_family=None,
            thumbnail=None,
            total_uses=10,
            success_count=8,
        )

        assert template.success_rate == 80.0

    def test_increment_usage(self):
        """测试增加使用次数"""
        template = WorkflowTemplate(
            id="test-1",
            name="测试",
            description=None,
            icon="⚙️",
            engine_scope=EngineScope.LOCAL,
            media_type=MediaType.IMAGE,
            task_type=TaskType.TXT2IMG,
            schema_version="v2.0",
            target_engine="comfyui",
            api_workflow={"1": {}},
            frontend_workflow=None,
            topological_order=None,
            requires_image=False,
            min_vram_mb=4000,
            estimated_time_sec=30,
            is_published=False,
            is_draft=True,
            sort_order=0,
            is_builtin=False,
            model_family=None,
            thumbnail=None,
        )

        assert template.total_uses == 0
        assert template.success_count == 0

        template.increment_usage(success=True)
        assert template.total_uses == 1
        assert template.success_count == 1

        template.increment_usage(success=False)
        assert template.total_uses == 2
        assert template.success_count == 1

    def test_publish_workflow(self):
        """测试发布工作流"""
        # 创建参数面单
        param = ExposedParam(
            key="seed",
            label="随机种子",
            type="seed",
            value_type="int",
            default=-1,
            hidden=False,
            inject=[InjectTarget(node_id="3", field="seed")],
        )
        schema = ParamSchema(
            id="schema-1",
            workflow_template_id="test-1",
            is_default=True,
            name="默认参数",
            description=None,
            version="1.0.0",
            engine_type="comfyui",
            fields=[param],
            is_builtin=False,
            is_published=False,
            category=None,
        )

        template = WorkflowTemplate(
            id="test-1",
            name="测试",
            description=None,
            icon="⚙️",
            engine_scope=EngineScope.LOCAL,
            media_type=MediaType.IMAGE,
            task_type=TaskType.TXT2IMG,
            schema_version="v2.0",
            target_engine="comfyui",
            api_workflow={"1": {}},
            frontend_workflow=None,
            topological_order=None,
            requires_image=False,
            min_vram_mb=4000,
            estimated_time_sec=30,
            is_published=False,
            is_draft=True,
            sort_order=0,
            is_builtin=False,
            model_family=None,
            thumbnail=None,
            param_schemas=[schema],
        )

        assert not template.is_published
        assert template.is_draft

        template.publish()

        assert template.is_published
        assert not template.is_draft


class TestParamSchema:
    """ParamSchema 实体测试"""

    def test_create_param_schema(self):
        """测试创建参数面单"""
        param = ExposedParam(
            key="seed",
            label="随机种子",
            type="seed",
            value_type="int",
            default=-1,
            hidden=False,
            inject=[InjectTarget(node_id="3", field="seed")],
        )

        schema = ParamSchema(
            id="schema-1",
            workflow_template_id="template-1",
            is_default=True,
            name="默认参数",
            description="默认参数面单",
            version="1.0.0",
            engine_type="comfyui",
            fields=[param],
            is_builtin=False,
            is_published=False,
            category="default",
        )

        assert schema.id == "schema-1"
        assert schema.name == "默认参数"
        assert len(schema.fields) == 1
        assert schema.fields[0].key == "seed"

    def test_get_visible_fields(self):
        """测试获取可见字段"""
        visible_param = ExposedParam(
            key="seed",
            label="随机种子",
            type="seed",
            value_type="int",
            default=-1,
            hidden=False,
            inject=[InjectTarget(node_id="3", field="seed")],
        )

        hidden_param = ExposedParam(
            key="hidden_param",
            label="隐藏参数",
            type="text",
            value_type="string",
            default="",
            hidden=True,
            inject=[InjectTarget(node_id="4", field="text")],
        )

        schema = ParamSchema(
            id="schema-1",
            workflow_template_id="template-1",
            is_default=True,
            name="测试参数",
            description=None,
            version="1.0.0",
            engine_type="comfyui",
            fields=[visible_param, hidden_param],
            is_builtin=False,
            is_published=False,
            category=None,
        )

        visible_fields = schema.get_visible_fields()
        assert len(visible_fields) == 1
        assert visible_fields[0].key == "seed"
