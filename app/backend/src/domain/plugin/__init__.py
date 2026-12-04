"""
Plugin 领域模块
"""

from .datatypes import (
    DataType,
    TransportMode,
    WidgetType,
    get_all_datatypes,
    get_datatype,
    is_compatible,
    register_datatype,
    resolve_type_alias,
)
from .manifest import (
    PluginManifest,
    PluginMetadata,
    PortDefinition,
    build_manifest_from_pydantic,
)

__all__ = [
    # datatypes
    "DataType",
    "TransportMode",
    "WidgetType",
    "get_all_datatypes",
    "get_datatype",
    "is_compatible",
    "register_datatype",
    "resolve_type_alias",
    # manifest
    "PluginManifest",
    "PluginMetadata",
    "PortDefinition",
    "build_manifest_from_pydantic",
]
