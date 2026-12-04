"""
插件基类

所有插件必须继承 PluginBase 并实现其抽象方法
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from pydantic import BaseModel


class PluginMetadata(BaseModel):
    """插件元数据"""
    name: str                    # 插件名称（唯一标识）
    display_name: str            # 显示名称（中文）
    version: str                 # 版本号
    author: str                  # 作者
    description: str             # 描述
    icon: Optional[str] = None   # 图标 URL
    tags: list[str] = []         # 标签
    category: str = "plugin"     # 分类（builtin/plugin/param_schema/workflow_template）
    role: str = "process"        # 节点角色：input | process | output | side_effect | branch | blocking


class PluginParameterConfig(BaseModel):
    """参数配置元数据"""
    pinnable: bool = True        # 是否可暴露为输入端口
    importance: int = 5          # 重要性等级 (1-10)，决定默认显示/折叠
    default_pinned: bool = False # 是否默认暴露为端口
    advanced: bool = False       # 高级/调试参数，前端默认折叠到"高级参数"区


class PluginBase(ABC):
    """插件基类"""

    @property
    @abstractmethod
    def metadata(self) -> PluginMetadata:
        """返回插件元数据"""
        pass

    @abstractmethod
    def get_input_schema(self) -> type[BaseModel]:
        """返回输入 Schema"""
        pass

    @abstractmethod
    def get_output_schema(self) -> type[BaseModel]:
        """返回输出 Schema"""
        pass

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        """
        返回参数配置（可选实现）

        Returns:
            参数名 -> 配置的映射
        """
        return {}

    def get_manifest(self):
        """
        返回插件 Manifest（新增方法）

        默认实现：从 Pydantic Schema + get_parameter_config() 反射生成。
        子类可覆盖此方法以提供自定义 Manifest。

        Returns:
            PluginManifest 实例
        """
        import sys
        from pathlib import Path

        # 动态导入 domain.plugin.manifest（避免循环依赖）
        backend_src = Path(__file__).parent.parent / "backend" / "src"
        if str(backend_src) not in sys.path:
            sys.path.insert(0, str(backend_src))

        from domain.plugin.manifest import build_manifest_from_pydantic

        meta = self.metadata
        param_config = self.get_parameter_config()

        # 转换 PluginParameterConfig 为字典格式
        param_config_dict = {
            key: {
                "pinnable": cfg.pinnable,
                "importance": cfg.importance,
                "default_pinned": cfg.default_pinned,
                "advanced": cfg.advanced,
            }
            for key, cfg in param_config.items()
        }

        return build_manifest_from_pydantic(
            name=meta.name,
            display_name=meta.display_name,
            version=meta.version,
            input_schema=self.get_input_schema(),
            output_schema=self.get_output_schema(),
            parameter_config=param_config_dict,
            author=meta.author,
            description=meta.description,
            icon=meta.icon,
            tags=meta.tags,
            category=meta.category,
        )

    @abstractmethod
    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行插件逻辑

        Args:
            inputs: 输入数据（已校验）
            context: 执行上下文（session_id, user_id, llm_id 等）

        Returns:
            输出数据（符合 output_schema）
        """
        pass

    def validate_inputs(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """校验输入数据"""
        schema = self.get_input_schema()
        validated = schema(**inputs)
        return validated.model_dump()

    def validate_outputs(self, outputs: Dict[str, Any]) -> Dict[str, Any]:
        """校验输出数据"""
        schema = self.get_output_schema()
        validated = schema(**outputs)
        return validated.model_dump()
