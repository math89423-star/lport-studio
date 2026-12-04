"""Steward 工具网关（LangChain tool 定义 + 审批/审计边界）。

读工具直接执行并记录审计；写工具只创建审批，绝不直接改文件或数据库。
所有工具返回 JSON 字符串，异常转成 ``{"ok": false, "error": ...}``，避免
tool call 抛裸异常污染 LLM 循环。
"""

from __future__ import annotations

import json
from typing import Any, Literal, Optional

from langchain_core.tools import tool
from pydantic import BaseModel, ConfigDict, Field

from src.models.workflow_template import WorkflowTemplate
from src.services.steward.approval_service import StewardApprovalService
from src.services.steward.audit_service import StewardAuditService
from src.services.steward.comfy_control_service import ACTION_LABELS, StewardComfyControlService
from src.services.steward.context import current_callback, current_session_id
from src.services.steward.download_service import StewardDownloadService
from src.services.steward.environment_service import StewardEnvironmentService
from src.services.steward.file_service import StewardFileService
from src.services.steward.asset_cover_service import StewardAssetCoverService
from src.services.steward.host_process_service import StewardHostProcessControlService
from src.services.steward.host_system_service import StewardHostSystemService
from src.services.steward.llama_control_service import (
    ACTION_LABELS as LLAMA_ACTION_LABELS,
    LLAMA_MODEL_FILE,
    LLAMA_SERVICE_NAME,
    StewardLlamaControlService,
)
from src.services.steward.log_service import StewardLogService
from src.services.steward.model_delete_service import StewardModelDeletionService
from src.services.steward.model_service import StewardModelService
from src.services.steward.permission_service import StewardPermissionService
from src.services.steward.plugin_service import StewardPluginService
from src.services.steward.workflow_service import StewardWorkflowService
from src.utils.logger import global_logger


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _parse_tool_json(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return {'found': False, 'reason': '工具返回无法解析的结果'}
        return parsed if isinstance(parsed, dict) else {'found': False, 'reason': '工具返回非对象'}
    return {'found': False, 'reason': '工具返回类型不支持'}


def _err(exc: Exception) -> str:
    return _json({'ok': False, 'error': str(exc)})


def _format_bytes(value: int) -> str:
    size = float(max(0, int(value)))
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if size < 1024 or unit == 'TB':
            return f'{size:.1f} {unit}' if unit != 'B' else f'{int(size)} B'
        size /= 1024
    return f'{size:.1f} TB'


def _emit_artifact(kind: str, title: str, summary: str, payload: dict[str, Any]) -> None:
    callback = current_callback()
    if callback:
        try:
            callback.on_artifact(kind, title, summary, payload)
        except Exception:
            pass


def _emit_approval(approval: dict[str, Any]) -> None:
    callback = current_callback()
    if callback:
        try:
            callback.on_approval(approval)
        except Exception:
            pass


def _audit(tool_name: str, args: dict[str, Any], summary: str, status: str = 'ok', permission: str = 'read') -> None:
    StewardAuditService.record(
        session_id=current_session_id(),
        tool_name=tool_name,
        permission=permission,
        args=args,
        status=status,
        summary=summary,
    )


# ── Pydantic 参数面单 ──

class EmptyInput(BaseModel):
    model_config = ConfigDict(extra='forbid')


class EnvHealthInput(BaseModel):
    model_config = ConfigDict(extra='forbid')


class ModelInventoryInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    gpu_id: Optional[int] = Field(default=None, description='只盘点指定 GPU 节点；留空汇总全部节点。')


class ModelSearchInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    query: str = Field(description='模型关键词，例如“Flux.1 dev”“SDXL anime”。')
    limit: int = Field(default=8, ge=1, le=12, description='返回候选数量，1-12。')


class ModelFilesInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    category: str = Field(default='', description='只列指定分类，例如 checkpoints / loras；留空列出全部。')
    query: str = Field(default='', description='按相对路径模糊筛选；留空不筛选。')
    limit: int = Field(default=50, ge=1, le=200, description='返回文件数量，1-200。')


class ModelDeleteRequestInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    paths: list[str] = Field(
        min_length=1,
        max_length=20,
        description='模型根目录下的精确相对路径数组，例如 ["loras/foo.safetensors"]；必须来自 model_files，禁止通配符和目录。',
    )
    reason: str = Field(default='', description='为什么删除这些文件，写给审批人看。')


class FileOpsInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    operation: Literal['list', 'stat', 'read', 'write', 'mkdir', 'copy', 'move', 'delete'] = Field(
        description='文件操作：list/stat/read 读取；write/mkdir/copy/move/delete 直接写入或删除。',
    )
    root: Literal['models', 'instance', 'uploads', 'workspace'] = Field(
        default='models',
        description='L-Port 托管根：models=ComfyUI 模型目录，instance=实例目录，uploads=上传目录，workspace=管家工作区。',
    )
    path: str = Field(default='', description='根目录内的相对路径；也接受已落在该根目录内的绝对路径。')
    destination_root: Optional[Literal['models', 'instance', 'uploads', 'workspace']] = Field(
        default=None, description='copy/move 的目标根；留空表示与 source 同根。',
    )
    destination: str = Field(default='', description='copy/move 的目标路径。')
    content: str = Field(default='', description='write 写入的 UTF-8 文本。')
    recursive: bool = Field(default=False, description='list 是否递归；delete 是否允许递归删除目录。')
    overwrite: bool = Field(default=False, description='copy/move/write 是否允许覆盖已存在目标。')
    exist_ok: bool = Field(default=True, description='mkdir 时目录已存在是否允许。')


class ModelCoverSetInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    model_filename: str = Field(description='模型权重文件名，例如 Illustrious-XL-v2.0.safetensors。')
    image_path: str = Field(description='封面图片路径，通常位于 models/checkpoints 下；也接受 uploads/instance 内路径。')
    reason: str = Field(default='', description='为什么设置这个封面。')


class WorkflowListInput(BaseModel):
    model_config = ConfigDict(extra='forbid')


class WorkflowInspectInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    template_id: str = Field(default='', description='已注册模板 ID；与 workflow_json 二选一。')
    workflow_json: str = Field(default='', description='待诊断的 ComfyUI 工作流 JSON 原文；与 template_id 二选一。')


class QueueStatusInput(BaseModel):
    model_config = ConfigDict(extra='forbid')


class LogsTailInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(default='lport.log', description='日志文件名，只允许 lport.log / backend.log / queue_worker.log / error.log。')
    lines: int = Field(default=60, ge=1, le=200, description='读取尾部行数，1-200。')


class PromptCraftLookupInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    query: str = Field(min_length=1, description='提示词工艺关键词，例如 anima 格式 / seedream / 换装 / 负向词 / 光影。')


class TagLookupInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    query: str = Field(default='', description='要搜索的视觉概念；与 tags 至少提供一个。')
    tags: list[str] = Field(
        default_factory=list,
        max_length=20,
        description='要核验和查详情的英文 Danbooru 标签，最多 20 个；与 query 至少提供一个。',
    )
    category_hint: str = Field(default='', description='可选的标签分类过滤，例如 body / clothing / pose / scene / style。')
    top_k: int = Field(default=10, ge=1, le=20, description='概念搜索返回数量，1-20。')


class CloudEngineStatusInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    include_quota: bool = Field(
        default=False,
        description='是否对当前激活 Provider 做只读额度探测；不调用生成接口，不扣费。',
    )


class ModelDownloadRequestInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    url: str = Field(description='HuggingFace 或 ModelScope 的 https 直链，必须是 resolve/download 文件 URL。')
    category: str = Field(description='ComfyUI models 下已存在的子目录，例如 checkpoints / loras / vae。')
    filename: str = Field(description='落盘文件名，不能包含路径分隔符。')
    size_bytes: int = Field(default=0, ge=0, description='可选的文件字节数，用于下载前校验与进度。')
    expected_sha256: str = Field(default='', description='可选的 sha256，下载完成后强校验。')
    reason: str = Field(default='', description='为什么要下载，写给审批人看。')


class WorkflowRegisterRequestInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(description='新模板名称。')
    workflow_json: str = Field(description='ComfyUI API 或前端格式工作流 JSON 原文。')
    category: str = Field(default='steward', description='模板分类，建议使用简短英文/中文标识。')
    task_type: str = Field(default='txt2img', description='任务类型，例如 txt2img / img2img / upscale。')
    description: str = Field(default='', description='模板用途说明。')
    reason: str = Field(default='', description='为什么要注册，写给审批人看。')


class WorkflowRescanRequestInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    template_id: str = Field(description='要重扫参数面单的模板 ID。')
    reason: str = Field(default='', description='为什么要重扫。')


class ConfigUpdateRequestInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    gpu_id: int = Field(description='要修改的 GPU 节点 ID。')
    models_path: str = Field(default='', description='ComfyUI models 绝对路径；留空不改。')
    custom_nodes_path: str = Field(default='', description='ComfyUI custom_nodes 绝对路径；留空不改。')
    url: str = Field(default='', description='ComfyUI 服务 http(s) 地址；留空不改。')
    reason: str = Field(default='', description='为什么要修改，写给审批人看。')


class HostServiceControlInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['free_vram', 'restart', 'start', 'stop'] = Field(
        description='free_vram 卸载模型缓存释放显存（仅 ComfyUI）；start 启动已离线服务；restart 重启进程；stop 关闭进程。',
    )
    service: Literal['comfyui', 'llama'] = Field(
        default='comfyui',
        description='目标本地推理服务：comfyui 或 llama。',
    )
    gpu_id: Optional[int] = Field(default=None, description='目标 ComfyUI 本地节点 ID；llama 忽略此参数。')
    force: bool = Field(
        default=False,
        description='ComfyUI 队列有任务时是否强制中断；只有用户明确要求中断正在跑的任务时才传 true。',
    )
    reason: str = Field(default='', description='为什么要做这个服务动作，写给审批人看。')


class HostProcessStopInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    pid: int = Field(ge=5, description='要停止的进程 PID；必须来自宿主系统快照，不能猜。')
    name: str = Field(min_length=1, description='PID 对应的进程名，用于宿主侧二次校验；例如 NVIDIA Overlay、chrome。')
    reason: str = Field(default='', description='为什么要停止这个进程，写给审批人看。')


class PluginInventoryInput(BaseModel):
    model_config = ConfigDict(extra='forbid')


class PluginInstallRequestInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    spec: str = Field(description='npm 插件包名；官方 @deepseek-ai/dsh-* 自动对齐运行时，第三方包必须带明确版本。')
    risk_ack: bool = Field(default=False, description='安装第三方 npm 插件前必须由用户明确确认风险，并对本工具传 true。')
    reason: str = Field(default='', description='为什么要安装，写给审批人看。')


class PluginToggleRequestInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(description='已安装的 DSH 插件包名，例如 @deepseek-ai/dsh-experimental-auto-review。')
    enabled: bool = Field(description='true 启用，false 停用；只影响 bundle 选择。')
    reason: str = Field(default='', description='为什么要启停，写给审批人看。')


class PluginRemoveRequestInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(description='要移除的 DSH 插件包名；不能移除 DSH 核心 bundle。')
    reason: str = Field(default='', description='为什么要移除，写给审批人看。')


class SkillToggleRequestInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(description='本地技能目录名，例如 lport-model-curation；核心 lport-steward-ops 不能停用。')
    enabled: bool = Field(description='true 启用，false 停用；下一轮对话生效。')
    reason: str = Field(default='', description='为什么要启停，写给审批人看。')


class SkillRemoveRequestInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(description='要删除的本地技能目录名；核心 lport-steward-ops 不能删除。')
    reason: str = Field(default='', description='为什么要删除，写给审批人看。')


# ── 读工具 ──

@tool(args_schema=EnvHealthInput)
def env_health() -> str:
    """检查 L-Port 当前环境健康状态，包括数据库、ComfyUI 节点、模型目录、LLM 配置和任务队列。它只读探测，不会修改任何配置或文件。返回可直接转述给用户的检查项列表和总体状态。"""
    args: dict[str, Any] = {}
    try:
        data = StewardEnvironmentService.health()
        _emit_artifact('environment', '环境体检报告', f'总体状态: {data["status"]}', data)
        _audit('env_health', args, f'环境体检: {data["status"]}')
        return _json({'ok': True, **data})
    except Exception as exc:
        _audit('env_health', args, f'体检失败: {exc}', 'error')
        return _err(exc)


@tool(args_schema=EmptyInput)
def host_system_status() -> str:
    """读取 Windows 宿主的系统快照：CPU/内存/GPU/磁盘、占用最高的进程、GPU 占用进程（含 PID/进程名/本地显存），以及 ComfyUI 与 llama.cpp 两个本地服务的状态。只读探测，不会启动、停止或修改任何东西。用户问“机器现在什么情况/谁在占显存/llama 在不在”时调用；需要停止某个第三方进程时，从 `system.gpu_processes` 取精确 PID 和进程名。"""
    args: dict[str, Any] = {}
    try:
        data = StewardHostSystemService.snapshot()
        system = data.get('system') or {}
        services = data.get('services') or {}
        gpu = (system.get('gpus') or [{}])[0]
        summary = (
            f'GPU {gpu.get("free_mb", "?")} MB 空闲 · '
            f'ComfyUI {services.get("comfyui", {}).get("status", "?")} · '
            f'llama {services.get("llama", {}).get("status", "?")}'
        )
        _emit_artifact('host_system', '宿主系统快照', summary, data)
        _audit('host_system_status', args, summary)
        return _json({'ok': True, **data})
    except Exception as exc:
        _audit('host_system_status', args, f'系统快照失败: {exc}', 'error')
        return _err(exc)


@tool(args_schema=ModelInventoryInput)
def model_inventory(gpu_id: Optional[int] = None) -> str:
    """盘点 L-Port 已缓存的 ComfyUI 模型资产，按分类统计数量并给出去重后的样例。它只读取资产缓存，不会扫描磁盘或下载模型。适合在用户问“现在有哪些模型”时调用。"""
    args = {'gpu_id': gpu_id}
    try:
        data = StewardModelService.inventory(gpu_id)
        _emit_artifact('models', '模型资产盘点', f'共 {data["total_models"]} 个模型 / {data["category_count"]} 个分类', data)
        _audit('model_inventory', args, f'模型盘点: {data["total_models"]}')
        return _json({'ok': True, **data})
    except Exception as exc:
        _audit('model_inventory', args, f'盘点失败: {exc}', 'error')
        return _err(exc)


@tool(args_schema=ModelSearchInput)
def model_search(query: str, limit: int = 8) -> str:
    """在 HuggingFace 检索公开模型仓库，返回候选 ID、下载量、点赞数和仓库链接。它只做检索，不会下载文件。用户想找最新模型时先调用它，再让用户确认具体文件和落盘分类。"""
    args = {'query': query, 'limit': limit}
    try:
        data = StewardModelService.search(query, limit)
        _emit_artifact('model_search', '模型检索结果', f'{data["count"]} 个候选 · {query}', data)
        _audit('model_search', args, f'检索: {query}')
        return _json({'ok': True, **data})
    except Exception as exc:
        _audit('model_search', args, f'检索失败: {exc}', 'error')
        return _err(exc)


@tool(args_schema=ModelFilesInput)
def model_files(category: str = '', query: str = '', limit: int = 50) -> str:
    """列出模型根目录下的真实模型文件，返回相对路径、分类、大小和修改时间。它只读磁盘，不会删除或移动任何文件；用于下载前避免重复，以及删除前核对精确文件。路径形如 ``loras/foo.safetensors``，必须原样传给删除工具，不能凭文件名猜路径。"""
    args = {'category': category, 'query': query, 'limit': limit}
    try:
        data = StewardModelDeletionService.list_files(category, query, limit)
        _audit('model_files', args, f'模型文件: {data["total"]}')
        return _json({'ok': True, **data})
    except Exception as exc:
        _audit('model_files', args, f'模型文件读取失败: {exc}', 'error')
        return _err(exc)


@tool(args_schema=WorkflowListInput)
def workflow_list() -> str:
    """列出 L-Port 已注册的工作流模板，只返回 ID、名称、任务类型、模型族、显存门槛和参数数量。它绝不返回工作流内部连线或 class_type，避免泄露黑箱结构。用于让用户选择要诊断或重扫的模板，也用于判断本地显存是否够跑。"""
    args: dict[str, Any] = {}
    try:
        rows = WorkflowTemplate.query.order_by(WorkflowTemplate.updated_at.desc()).limit(60).all()
        items = [
            {
                'id': row.id,
                'name': row.name,
                'task_type': row.task_type,
                'category': row.category,
                'engine_scope': row.engine_scope,
                'model_family': row.model_family,
                'min_vram_mb': row.min_vram_mb,
                'requires_image': bool(row.requires_image),
                'estimated_time_sec': row.estimated_time_sec,
                'success_rate': row.success_rate,
                'param_count': len(row.get_visible_params()),
                'is_published': row.is_published,
            }
            for row in rows
        ]
        _emit_artifact('workflow_list', '工作流模板', f'共 {len(items)} 个模板', {'items': items})
        _audit('workflow_list', args, f'模板列表: {len(items)}')
        return _json({'ok': True, 'items': items})
    except Exception as exc:
        _audit('workflow_list', args, f'列表失败: {exc}', 'error')
        return _err(exc)


@tool(args_schema=WorkflowInspectInput)
def workflow_inspect(template_id: str = '', workflow_json: str = '') -> str:
    """诊断一个已注册模板或用户粘贴的 ComfyUI 工作流，返回参数面单摘要、缺失节点、缺失模型和警告。它不会把原始工作流 JSON 回传给模型，也不会自动注册。适合在注册前先检查工作流是否能跑。"""
    args = {'template_id': template_id, 'workflow_json': workflow_json}
    try:
        data = StewardWorkflowService.inspect(template_id or None, workflow_json or None)
        _emit_artifact('workflow', '工作流诊断', f'{data.get("node_count", 0)} 节点 / {data.get("param_count", 0)} 参数', data)
        _audit('workflow_inspect', args, f'诊断: {data.get("name") or data.get("format")}')
        return _json({'ok': True, **data})
    except Exception as exc:
        _audit('workflow_inspect', args, f'诊断失败: {exc}', 'error')
        return _err(exc)


@tool(args_schema=QueueStatusInput)
def queue_status() -> str:
    """查看 L-Port 任务队列的排队数、执行中数、累计失败数和最近失败任务。它只读数据库，不会取消或重试任务。适合在用户问“现在忙不忙/有没有卡住”时调用。"""
    args: dict[str, Any] = {}
    try:
        data = StewardEnvironmentService.queue_snapshot()
        _emit_artifact('queue', '任务队列', f'排队 {data.get("queued", 0)} / 执行中 {data.get("running", 0)}', data)
        _audit('queue_status', args, f'队列: {data.get("queued", 0)}/{data.get("running", 0)}')
        return _json({'ok': True, **data})
    except Exception as exc:
        _audit('queue_status', args, f'队列读取失败: {exc}', 'error')
        return _err(exc)


@tool(args_schema=LogsTailInput)
def logs_tail(name: str = 'lport.log', lines: int = 60) -> str:
    """读取 L-Port 固定日志文件的尾部若干行，用于排查最近的异常。只允许 lport.log、backend.log、queue_worker.log、error.log 四个文件名。它不会读取任意路径，也不会修改日志。"""
    args = {'name': name, 'lines': lines}
    try:
        data = StewardLogService.tail(name, lines)
        _emit_artifact('logs', '日志尾部', f'{data["file"]} · {data.get("line_count", 0)} 行', data)
        _audit('logs_tail', args, f'日志: {data["file"]}')
        return _json({'ok': True, **data})
    except Exception as exc:
        _audit('logs_tail', args, f'日志读取失败: {exc}', 'error')
        return _err(exc)


@tool(args_schema=PromptCraftLookupInput)
def prompt_craft_lookup(query: str) -> str:
    """查询 L-Port 的提示词工艺知识库，覆盖模型族格式、换装/换背景、光影构图、负向词和云端自然语言。它只读取本地 Markdown，不调用任何生图 API，也不会消耗额度。用户问提示词怎么写、某模型族格式或自然语言/标签差异时调用；需要具体标签是否存在时改用 tag_lookup。"""
    args = {'query': query}
    try:
        from src.services.ai.tools.prompt_craft_tools import lookup_prompt_craft

        content = lookup_prompt_craft.invoke({'query': query})
        if not isinstance(content, str):
            content = str(content)
        found = bool(content.strip()) and not content.startswith('[错误]') and not content.startswith('[未找到')
        _audit('prompt_craft_lookup', args, f'提示词工艺: {query}')
        return _json({
            'ok': True,
            'query': query,
            'found': found,
            'content': content,
            'source': 'prompt_craft_guide.md',
            'note': '只返回本地工艺知识；标签事实必须再用 tag_lookup 核验。',
        })
    except Exception as exc:
        _audit('prompt_craft_lookup', args, f'提示词工艺读取失败: {exc}', 'error')
        return _err(exc)


@tool(args_schema=TagLookupInput)
def tag_lookup(
    query: str = '',
    tags: list[str] | None = None,
    category_hint: str = '',
    top_k: int = 10,
) -> str:
    """搜索 Danbooru 概念标签，并批量核验/查询标签详情。它复用本地词库与 Danbooru 校验，不生成图片、不扣费；query 用于“蓝色长发”这类概念，tags 用于已有英文标签的真实性核验。禁止用它编造标签；返回 found=false 时只能说明未命中或改用自然语言兜底。"""
    args = {'query': query, 'tags': tags or [], 'category_hint': category_hint, 'top_k': top_k}
    try:
        from src.services.ai.tools.glossary_tools import (
            lookup_tag_info,
            search_danbooru_tags,
            verify_tag,
        )

        query = (query or '').strip()
        normalized_tags = [tag.strip() for tag in (tags or []) if tag.strip()][:20]
        if not query and not normalized_tags:
            raise ValueError('query 和 tags 至少提供一个')

        search_result: dict[str, Any] | None = None
        if query:
            search_result = _parse_tool_json(
                search_danbooru_tags.invoke({
                    'query': query,
                    'category_hint': category_hint or '',
                    'top_k': max(1, min(int(top_k or 10), 20)),
                })
            )

        tag_items: list[dict[str, Any]] = []
        tags_found = False
        if normalized_tags:
            verify_result = _parse_tool_json(verify_tag.invoke({'tags': normalized_tags}))
            info_result = _parse_tool_json(lookup_tag_info.invoke({'tags': normalized_tags}))
            verify_by_tag = {
                str(item.get('tag') or ''): item
                for item in (verify_result.get('candidates') or [])
                if isinstance(item, dict)
            }
            info_by_tag = info_result.get('results') if isinstance(info_result.get('results'), dict) else {}
            for tag in normalized_tags:
                verified = verify_by_tag.get(tag) or {}
                detail = info_by_tag.get(tag) if isinstance(info_by_tag.get(tag), dict) else {}
                exists = bool(verified.get('exists'))
                tags_found = tags_found or exists
                tag_items.append({
                    'tag': tag,
                    'exists': exists,
                    'exists_local': bool(verified.get('exists_local')),
                    'exists_danbooru': bool(verified.get('exists_danbooru')),
                    'external_candidate': bool(verified.get('external_candidate')),
                    'zh_gloss': detail.get('zh_gloss') or '',
                    'category': detail.get('category') or '',
                    'subcategory': detail.get('subcategory') or '',
                    'post_count': detail.get('post_count') or 0,
                })

        _audit('tag_lookup', args, f'标签查询: {query or " / ".join(normalized_tags)}')
        return _json({
            'ok': True,
            'query': query,
            'search': search_result,
            'tags': {'found': tags_found, 'items': tag_items},
            'source': 'danbooru_glossary',
            'note': 'exists=false 的标签不得写入最终 prompt；中文概念未命中时保留自然语言兜底。',
        })
    except Exception as exc:
        _audit('tag_lookup', args, f'标签查询失败: {exc}', 'error')
        return _err(exc)


_EXECUTABLE_CLOUD_PROVIDERS = frozenset({'gpt_image', 'flux', 'novelai'})
_CLOUD_PROVIDER_NOTES = {
    'gpt_image': 'OpenAI / VectorEngine 兼容图像接口，当前可执行',
    'flux': 'Replicate Flux，当前可执行',
    'novelai': 'NovelAI 图像接口，当前可执行',
    'gemini': 'Gemini 图像执行未实现；配置存在也不代表可执行',
    'tsubaki': 'Tsubaki Provider 为占位，spec_pending，零发送',
    'seedream': '仅提示词语法支持；当前没有专用执行 Provider',
    'nano_banana': '仅提示词语法支持；当前没有专用执行 Provider',
    'cloudmodel': '提示词伞名，不是可执行 Provider',
}


@tool(args_schema=CloudEngineStatusInput)
def cloud_engine_status(include_quota: bool = False) -> str:
    """盘点 L-Port 云端引擎配置，返回 Provider、模型、激活状态、是否可执行和说明；可选只读额度探测。它不调用生成接口、不扣费，也绝不返回 API Key 明文。用户问“云端 API 能不能用 / 现在配了哪些 / 为什么云端失败”时调用；需要选本地还是云端时配合 model-routing 技能。"""
    args = {'include_quota': include_quota}
    try:
        from src.services.cluster.cloud_engine_config_service import CloudEngineConfigService
        from src.services.cluster.cloud_quota_probe import probe_quota

        configs = CloudEngineConfigService.list_all()
        items: list[dict[str, Any]] = []
        active_provider: str | None = None
        for config in configs:
            item = config.to_dict()
            provider = str(config.provider or '').strip().lower()
            supported = provider in _EXECUTABLE_CLOUD_PROVIDERS
            if config.is_active:
                active_provider = provider
            item.update({
                'provider_supported': supported,
                'executable': bool(supported and config.is_active),
                'execution_note': _CLOUD_PROVIDER_NOTES.get(provider, '未识别的 Provider；不要假设可执行'),
            })
            if include_quota and config.is_active:
                try:
                    item['quota'] = probe_quota(provider, config.api_key, config.base_url)
                except Exception as exc:
                    item['quota'] = {'kind': 'unavailable', 'note': f'额度探测失败: {exc}'}
            items.append(item)

        _emit_artifact(
            'cloud_engines',
            '云端引擎状态',
            f'{len(items)} 个配置 / {sum(1 for item in items if item["executable"])} 个可执行',
            {'items': items},
        )
        _audit('cloud_engine_status', args, f'云端引擎: {len(items)} 个配置')
        return _json({
            'ok': True,
            'items': items,
            'active_provider': active_provider,
            'executable_providers': sorted(_EXECUTABLE_CLOUD_PROVIDERS),
            'source': 'cloud_engine_configs',
            'note': '可执行仅表示代码链路已实现且配置已激活；额度/单价以 Provider 返回为准，不保证免费。',
        })
    except Exception as exc:
        _audit('cloud_engine_status', args, f'云端引擎读取失败: {exc}', 'error')
        return _err(exc)


# ── DSH 插件与技能管理 ──
@tool(args_schema=PluginInventoryInput)
def plugin_inventory() -> str:
    """盘点 L-Port DSH profile 当前的插件 bundle、已安装插件和本地技能。只读，不会安装、启停或移除任何东西。用于回答“她有哪些插件/技能”以及安装后核验。"""
    args: dict[str, Any] = {}
    try:
        data = StewardPluginService.inventory()
        _emit_artifact(
            'plugins',
            'DSH 插件与技能',
            f'{len(data["plugins"])} 个插件 / {len(data["skills"])} 个技能',
            data,
        )
        _audit('plugin_inventory', args, f'插件盘点: {len(data["plugins"])} 插件 / {len(data["skills"])} 技能')
        return _json({'ok': True, **data})
    except Exception as exc:
        _audit('plugin_inventory', args, f'插件盘点失败: {exc}', 'error')
        return _err(exc)


@tool(args_schema=PluginInstallRequestInput)
def plugin_install_request(spec: str, risk_ack: bool = False, reason: str = '') -> str:
    """为安装 DSH 插件创建审批，不会立即安装。官方 @deepseek-ai/dsh-* 自动对齐运行时版本；第三方 npm 包必须带明确版本，并需要用户明确确认宿主权限风险后才能传 risk_ack=true。批准后由审批执行器安装并加入 bundle。"""
    args = {'spec': spec, 'reason': reason, 'risk_ack': risk_ack}
    try:
        checked = StewardPluginService.validate_spec(spec, risk_ack)
        approval = StewardApprovalService.create(
            session_id=current_session_id(),
            tool_name='plugin_install_request',
            args=args,
            summary=f'安装 DSH 插件 {checked["name"]}',
            details={
                'name': checked['name'],
                'spec': checked['spec'],
                'official': checked['official'],
                'reason': reason,
                'warning': (
                    '官方 DSH bundle，会以 steward 宿主权限在 DSH 进程内加载。'
                    if checked['official'] else
                    '第三方 npm 插件，会以 steward 宿主权限在 DSH 进程内加载；安装阶段已禁用生命周期脚本。'
                ),
            },
        )
        _emit_approval(approval)
        _audit('plugin_install_request', args, f'创建插件安装审批: {checked["name"]}', 'pending', 'write')
        return _json({'ok': True, 'status': 'pending_approval', 'approval': approval,
                      'message': '插件安装审批已创建；批准后才会安装并启用。'})
    except Exception as exc:
        _audit('plugin_install_request', args, f'插件安装审批失败: {exc}', 'error', 'write')
        return _err(exc)


@tool(args_schema=PluginToggleRequestInput)
def plugin_toggle_request(name: str, enabled: bool, reason: str = '') -> str:
    """为启用或停用已安装的 DSH 插件 bundle 创建审批。只改 profile 的 bundle 选择，不会安装或删除包，也不会操作核心 dsh-base/dsh-headless。"""
    args = {'name': name, 'enabled': enabled, 'reason': reason}
    try:
        clean_name = StewardPluginService._validate_name(name)
        approval = StewardApprovalService.create(
            session_id=current_session_id(),
            tool_name='plugin_toggle_request',
            args=args,
            summary=f'{"启用" if enabled else "停用"} DSH 插件 {clean_name}',
            details={'name': clean_name, 'enabled': bool(enabled), 'reason': reason,
                     'warning': 'DSH 插件会随 profile 重新加载，影响所有使用该 profile 的会话。'},
        )
        _emit_approval(approval)
        _audit('plugin_toggle_request', args, f'创建插件启停审批: {clean_name}', 'pending', 'write')
        return _json({'ok': True, 'status': 'pending_approval', 'approval': approval,
                      'message': '插件启停审批已创建；批准后才会修改 bundle 选择。'})
    except Exception as exc:
        _audit('plugin_toggle_request', args, f'插件启停审批失败: {exc}', 'error', 'write')
        return _err(exc)


@tool(args_schema=PluginRemoveRequestInput)
def plugin_remove_request(name: str, reason: str = '') -> str:
    """为移除 DSH 插件 bundle 创建审批。会先从 bundle 选择中移除，再执行 pnpm remove；核心 dsh-base/dsh-headless 受保护。"""
    args = {'name': name, 'reason': reason}
    try:
        clean_name = StewardPluginService._validate_name(name)
        approval = StewardApprovalService.create(
            session_id=current_session_id(),
            tool_name='plugin_remove_request',
            args=args,
            summary=f'移除 DSH 插件 {clean_name}',
            details={'name': clean_name, 'reason': reason,
                     'warning': '移除会同时卸载依赖；失败的移除可能留下部分文件，需人工复核。'},
        )
        _emit_approval(approval)
        _audit('plugin_remove_request', args, f'创建插件移除审批: {clean_name}', 'pending', 'write')
        return _json({'ok': True, 'status': 'pending_approval', 'approval': approval,
                      'message': '插件移除审批已创建；批准后才会执行。'})
    except Exception as exc:
        _audit('plugin_remove_request', args, f'插件移除审批失败: {exc}', 'error', 'write')
        return _err(exc)


@tool(args_schema=SkillToggleRequestInput)
def skill_toggle_request(name: str, enabled: bool, reason: str = '') -> str:
    """为启用或停用本地技能目录创建审批。技能是 SKILL.md 指令包，不是插件；启停只移动 profile 的 skills 目录，下一轮对话生效。核心 lport-steward-ops 受保护。"""
    args = {'name': name, 'enabled': enabled, 'reason': reason}
    try:
        clean_name = StewardPluginService.validate_skill_name(name)
        current = next((item for item in StewardPluginService.skills() if item['name'] == clean_name), None)
        if not current:
            raise ValueError(f'{clean_name} 不存在或已被移除')
        if current['enabled'] == enabled:
            raise ValueError(f'{clean_name} 当前已经是{"启用" if enabled else "停用"}状态')
        approval = StewardApprovalService.create(
            session_id=current_session_id(),
            tool_name='skill_toggle_request',
            args=args,
            summary=f'{"启用" if enabled else "停用"}本地技能 {clean_name}',
            details={'name': clean_name, 'enabled': bool(enabled), 'reason': reason,
                     'warning': '技能只影响青汐的操作规程，不会执行代码；启停后下一轮对话生效。'},
        )
        _emit_approval(approval)
        _audit('skill_toggle_request', args, f'创建技能启停审批: {clean_name}', 'pending', 'write')
        return _json({'ok': True, 'status': 'pending_approval', 'approval': approval,
                      'message': '技能启停审批已创建；批准后下一轮对话生效。'})
    except Exception as exc:
        _audit('skill_toggle_request', args, f'技能启停审批失败: {exc}', 'error', 'write')
        return _err(exc)


@tool(args_schema=SkillRemoveRequestInput)
def skill_remove_request(name: str, reason: str = '') -> str:
    """为删除本地技能创建审批。技能目录会移入 profile 的 skills-trash，不再被 DSH 加载；核心 lport-steward-ops 不可删除。"""
    args = {'name': name, 'reason': reason}
    try:
        clean_name = StewardPluginService.validate_skill_name(name)
        current = next((item for item in StewardPluginService.skills() if item['name'] == clean_name), None)
        if not current:
            raise ValueError(f'{clean_name} 不存在或已被删除')
        approval = StewardApprovalService.create(
            session_id=current_session_id(),
            tool_name='skill_remove_request',
            args=args,
            summary=f'删除技能 {clean_name}',
            details={'name': clean_name, 'reason': reason,
                     'warning': '技能目录会移入 profile 的 skills-trash，不再被 DSH 加载。'},
        )
        _emit_approval(approval)
        _audit('skill_remove_request', args, f'创建技能删除审批: {clean_name}', 'pending', 'write')
        return _json({'ok': True, 'status': 'pending_approval', 'approval': approval,
                      'message': '技能删除审批已创建；批准后才会移除。'})
    except Exception as exc:
        _audit('skill_remove_request', args, f'技能删除审批失败: {exc}', 'error', 'write')
        return _err(exc)


# ── 写工具（只创建审批） ──

@tool(args_schema=ModelDownloadRequestInput)
def model_download_request(url: str, category: str, filename: str, size_bytes: int = 0,
                           expected_sha256: str = '', reason: str = '') -> str:
    """为指定模型文件创建下载审批，不会立即下载。工具会先检查域名白名单、目标分类、文件名和磁盘余量，审批通过后才在后台下载并原子落盘。用户确认前不要声称文件已经开始下载。"""
    args = {
        'url': url, 'category': category, 'filename': filename,
        'size_bytes': size_bytes, 'expected_sha256': expected_sha256, 'reason': reason,
    }
    try:
        checked = StewardDownloadService.validate(args)
        approval = StewardApprovalService.create(
            session_id=current_session_id(),
            tool_name='model_download_request',
            args=args,
            summary=f'下载模型 {checked["filename"]} → models/{checked["category"]}',
            details={
                'category': checked['category'],
                'filename': checked['filename'],
                'target_path': checked['target_path'],
                'size_bytes': checked['expected_size'],
                'sha256': checked['expected_sha256'],
                'reason': reason,
            },
        )
        _emit_approval(approval)
        _audit('model_download_request', args, f'创建下载审批: {filename}', 'pending', 'write')
        return _json({'ok': True, 'status': 'pending_approval', 'approval': approval,
                      'message': '审批已创建；用户批准后才会开始下载。'})
    except Exception as exc:
        _audit('model_download_request', args, f'下载审批失败: {exc}', 'error', 'write')
        return _err(exc)


@tool(args_schema=ModelDeleteRequestInput)
def model_delete_request(paths: list[str], reason: str = '') -> str:
    """为永久删除模型文件创建审批，不会立即删除。

    只接受 ``model_files`` 返回的、模型根目录下的精确相对路径，例如
    ``loras/foo.safetensors``；一次最多 20 个文件。只允许已知模型权重扩展名，
    拒绝目录、通配符、符号链接和路径穿越。审批通过后会删除物理文件，不可恢复；
    删除前应先把完整候选清单给用户确认。
    """
    args = {'paths': paths, 'reason': reason}
    try:
        checked = StewardModelDeletionService.validate(paths)
        categories = sorted({item['category'] for item in checked['items']})
        preview = checked['paths'][:5]
        if len(checked['paths']) > len(preview):
            preview.append(f'…另 {len(checked["paths"]) - len(preview)} 个')
        approval_args = {
            'paths': checked['paths'],
            'items': checked['items'],
            'reason': reason,
        }
        approval = StewardApprovalService.create(
            session_id=current_session_id(),
            tool_name='model_delete_request',
            args=approval_args,
            summary=f'永久删除 {checked["count"]} 个模型文件（{_format_bytes(checked["total_bytes"])}）',
            details={
                '文件数': checked['count'],
                '可释放': _format_bytes(checked['total_bytes']),
                '分类': categories,
                '文件': preview,
                '风险': '永久删除物理文件，不可恢复；只删文件，不删目录。',
                '理由': reason,
                'all_files': checked['paths'],
            },
        )
        _emit_approval(approval)
        _audit(
            'model_delete_request', args,
            f'创建模型删除审批: {checked["count"]} 个文件 / {_format_bytes(checked["total_bytes"])}',
            'pending', 'write',
        )
        return _json({
            'ok': True,
            'status': 'pending_approval',
            'approval': approval,
            'count': checked['count'],
            'total_bytes': checked['total_bytes'],
            'files': checked['paths'],
            'message': '删除审批已创建；批准后才会永久删除这些文件。',
        })
    except Exception as exc:
        _audit('model_delete_request', args, f'模型删除审批失败: {exc}', 'error', 'write')
        return _err(exc)


@tool(args_schema=FileOpsInput)
def file_ops(operation: str, root: str = 'models', path: str = '',
             destination_root: Optional[str] = None, destination: str = '',
             content: str = '', recursive: bool = False, overwrite: bool = False,
             exist_ok: bool = True) -> str:
    """L-Port 文件管理工具，执行方式由当前权限设置决定。

    支持列出/读取/写入/建目录/复制/移动/删除；不限制扩展名，可以处理模型、
    封面、驱动安装包、未完成下载残留等任意文件。所有路径都限制在用户授权的
    L-Port 托管根目录内（models/instance/uploads/workspace），拒绝路径穿越和
    删除根目录本身。完全模式下直接执行；审批模式下写入/删除会创建审批卡。
    """
    args = {
        'operation': operation, 'root': root, 'path': path,
        'destination_root': destination_root, 'destination': destination,
        'content': content, 'recursive': recursive, 'overwrite': overwrite,
        'exist_ok': exist_ok,
    }
    write_ops = {'write', 'mkdir', 'copy', 'move', 'delete'}
    try:
        if operation in write_ops and not StewardPermissionService.is_direct():
            approval = StewardApprovalService.create(
                session_id=current_session_id(),
                tool_name='file_ops',
                args=args,
                summary=f'文件操作 {operation}: {root}/{path}',
                details={
                    '操作': operation,
                    '根目录': root,
                    '路径': path,
                    '目标根目录': destination_root or '',
                    '目标路径': destination or '',
                    '说明': '审批模式下文件写入/删除需要确认；批准后才执行。',
                },
            )
            _emit_approval(approval)
            _audit('file_ops', args, f'创建文件操作审批: {operation} {root}/{path}', 'pending', 'write')
            return _json({
                'ok': True,
                'status': 'pending_approval',
                'approval': approval,
                'message': '审批模式下已创建文件操作审批；批准后才会执行。',
            })
        result = StewardFileService.execute(
            operation, root, path,
            destination_root=destination_root, destination=destination,
            content=content, recursive=recursive, overwrite=overwrite,
            exist_ok=exist_ok,
        )
        permission = 'write' if operation in write_ops else 'read'
        _audit('file_ops', args, f'文件操作 {operation}: {root}/{path}', 'ok', permission)
        return _json({'ok': True, 'status': 'executed', 'result': result})
    except Exception as exc:
        _audit('file_ops', args, f'文件操作失败 {operation}: {root}/{path}', 'error', 'write')
        return _err(exc)


@tool(args_schema=ModelCoverSetInput)
def model_cover_set(model_filename: str, image_path: str, reason: str = '') -> str:
    """把一张封面图片绑定为 L-Port 模型卡片的缩略图，写入 instance/thumbnails。

    前端 ModelCard 会读取 ``/api/assets/metadata/thumbnails/<model_filename>``；
    本工具会把图片转为 PNG 并按模型文件名写入，不只是复制到模型目录。用户要求
    “换封面 / 设置模型卡片封面”时使用。完全模式直接执行；审批模式创建审批卡。
    """
    args = {'model_filename': model_filename, 'image_path': image_path, 'reason': reason}
    try:
        if not StewardPermissionService.is_direct():
            approval = StewardApprovalService.create(
                session_id=current_session_id(),
                tool_name='model_cover_set',
                args=args,
                summary=f'绑定模型封面 {model_filename}',
                details={
                    '模型': model_filename,
                    '封面': image_path,
                    '理由': reason,
                    '说明': '审批模式下封面写入需要确认；批准后才写入 instance/thumbnails。',
                },
            )
            _emit_approval(approval)
            _audit('model_cover_set', args, f'创建封面绑定审批: {model_filename}', 'pending', 'write')
            return _json({
                'ok': True,
                'status': 'pending_approval',
                'approval': approval,
                'message': '审批模式下已创建封面绑定审批；批准后才会写入缩略图目录。',
            })
        result = StewardAssetCoverService.set_cover(model_filename, image_path)
        _emit_artifact('cover', '模型封面', result['model_filename'], result)
        _audit('model_cover_set', args, f'绑定模型封面: {model_filename}', 'ok', 'write')
        return _json({'ok': True, 'status': 'executed', 'result': result, 'message': '封面已写入 L-Port 缩略图目录，刷新模型卡片即可看到。'})
    except Exception as exc:
        _audit('model_cover_set', args, f'绑定模型封面失败: {model_filename}', 'error', 'write')
        return _err(exc)


@tool(args_schema=WorkflowRegisterRequestInput)
def workflow_register_request(name: str, workflow_json: str, category: str = 'steward',
                              task_type: str = 'txt2img', description: str = '', reason: str = '') -> str:
    """为工作流创建注册审批，不会立即写入模板库。工具会先诊断格式、缺失节点和缺失模型，并只把参数面单摘要放进审批卡。审批通过后才会落库并生成参数面单。"""
    args = {
        'name': name, 'workflow_json': workflow_json, 'category': category,
        'task_type': task_type, 'description': description, 'reason': reason,
    }
    try:
        probe = StewardWorkflowService.inspect(workflow_json=workflow_json)
        if probe.get('missing_nodes'):
            return _json({'ok': False, 'error': '工作流包含未安装节点，拒绝创建注册审批',
                          'missing_nodes': probe['missing_nodes']})
        approval = StewardApprovalService.create(
            session_id=current_session_id(),
            tool_name='workflow_register_request',
            args=args,
            summary=f'注册工作流模板「{name}」',
            details={
                'name': name,
                'category': category,
                'task_type': task_type,
                'node_count': probe.get('node_count', 0),
                'param_count': probe.get('param_count', 0),
                'missing_models': probe.get('missing_models', []),
                'requires_image': probe.get('requires_image', False),
                'reason': reason,
            },
        )
        _emit_approval(approval)
        _audit('workflow_register_request', args, f'创建注册审批: {name}', 'pending', 'write')
        return _json({'ok': True, 'status': 'pending_approval', 'approval': approval,
                      'message': '注册审批已创建；用户批准后才会写入模板库。'})
    except Exception as exc:
        _audit('workflow_register_request', args, f'注册审批失败: {exc}', 'error', 'write')
        return _err(exc)


@tool(args_schema=WorkflowRescanRequestInput)
def workflow_rescan_request(template_id: str, reason: str = '') -> str:
    """为已有模板的参数面单重扫创建审批。工具会先确认模板存在，但不会立即扫描或改库。审批通过后重新读取工作流并更新默认参数面单。"""
    args = {'template_id': template_id, 'reason': reason}
    try:
        template = WorkflowTemplate.query.filter_by(id=template_id).first()
        if not template:
            raise ValueError(f'模板 {template_id} 不存在')
        approval = StewardApprovalService.create(
            session_id=current_session_id(),
            tool_name='workflow_rescan_request',
            args=args,
            summary=f'重扫模板「{template.name}」的参数面单',
            details={'template_id': template_id, 'name': template.name, 'reason': reason},
        )
        _emit_approval(approval)
        _audit('workflow_rescan_request', args, f'创建重扫审批: {template.name}', 'pending', 'write')
        return _json({'ok': True, 'status': 'pending_approval', 'approval': approval,
                      'message': '重扫审批已创建；用户批准后才会更新参数面单。'})
    except Exception as exc:
        _audit('workflow_rescan_request', args, f'重扫审批失败: {exc}', 'error', 'write')
        return _err(exc)


@tool(args_schema=ConfigUpdateRequestInput)
def config_update_request(gpu_id: int, models_path: str = '', custom_nodes_path: str = '',
                          url: str = '', reason: str = '') -> str:
    """为 GPU/ComfyUI 节点配置变更创建审批，不会立即改库。工具会先校验节点存在、URL 协议和绝对路径，审批通过后才更新 models_path、custom_nodes_path 或服务地址。"""
    args = {
        'gpu_id': gpu_id, 'models_path': models_path, 'custom_nodes_path': custom_nodes_path,
        'url': url, 'reason': reason,
    }
    try:
        checked = StewardEnvironmentService.validate_gpu_config_args(args)
        approval = StewardApprovalService.create(
            session_id=current_session_id(),
            tool_name='config_update_request',
            args=args,
            summary=f'修改节点「{checked["name"]}」配置',
            details={**checked, 'reason': reason},
        )
        _emit_approval(approval)
        _audit('config_update_request', args, f'创建配置审批: {checked["name"]}', 'pending', 'write')
        return _json({'ok': True, 'status': 'pending_approval', 'approval': approval,
                      'message': '配置审批已创建；用户批准后才会修改节点配置。'})
    except Exception as exc:
        _audit('config_update_request', args, f'配置审批失败: {exc}', 'error', 'write')
        return _err(exc)


@tool(args_schema=HostServiceControlInput)
def host_service_control_request(service: str = 'comfyui', action: str = '',
                                 gpu_id: Optional[int] = None,
                                 force: bool = False, reason: str = '') -> str:
    """为本地推理服务创建生命周期/显存动作审批，不会立即执行。

    service=comfyui：free_vram 让节点卸载模型并清理缓存；start 启动已离线节点；
    restart 重启进程；stop 关闭进程。会先读取原生队列和显存，队列有任务时默认
    拒绝，只有用户明确要求中断时才传 force=true。

    service=llama：start / stop / restart 通过宿主 node daemon 控制 llama.cpp
    进程；llama 不支持 free_vram。启动需要宿主 daemon 在线，且 GPU 有余量。
    """
    service = (service or 'comfyui').strip().lower()
    args = {
        'service': service,
        'action': action,
        'gpu_id': gpu_id,
        'force': force,
        'reason': reason,
    }
    try:
        if service == 'comfyui':
            node, snapshot = StewardComfyControlService.prepare(gpu_id, action, force)
            label = ACTION_LABELS[action]
            suffix = '（强制中断任务）' if force else ''
            queue_text = (
                f'{snapshot["queue_running"]} 个执行中 / {snapshot["queue_pending"]} 个排队'
                if snapshot else '节点未运行'
            )
            vram_text = (
                f'{snapshot["vram_free_gb"]} / {snapshot["vram_total_gb"]} GB 空闲'
                if snapshot else '节点未运行'
            )
            summary = f'{label}「{node.name}」{suffix}'
            details = {
                '动作': label,
                '服务': 'ComfyUI',
                '节点': node.name,
                '队列': queue_text,
                '显存': vram_text,
                '强制': '是' if force else '否',
                '理由': reason,
            }
            target = node.name
        elif service == 'llama':
            if action == 'free_vram':
                raise ValueError('llama.cpp 没有卸载模型/释放显存的接口；要释放显存请用 stop 关闭 llama.cpp。')
            before = StewardLlamaControlService.prepare(action)
            label = LLAMA_ACTION_LABELS[action]
            summary = f'{label}「{LLAMA_SERVICE_NAME}」'
            details = {
                '动作': label,
                '服务': LLAMA_SERVICE_NAME,
                '模型': LLAMA_MODEL_FILE,
                '状态': '在线' if before else '离线',
                '端口': '8081',
                '理由': reason,
            }
            target = LLAMA_SERVICE_NAME
        else:
            raise ValueError(f'不支持的服务: {service}')

        approval = StewardApprovalService.create(
            session_id=current_session_id(),
            tool_name='host_service_control_request',
            args=args,
            summary=summary,
            details=details,
        )
        _emit_approval(approval)
        _audit(
            'host_service_control_request', args,
            f'创建服务动作审批: {details["动作"]} · {target}', 'pending', 'write',
        )
        return _json({
            'ok': True,
            'status': 'pending_approval',
            'approval': approval,
            'message': '审批已创建；用户批准后才会操作本地服务。',
        })
    except Exception as exc:
        _audit('host_service_control_request', args, f'服务动作审批失败: {exc}', 'error', 'write')
        return _err(exc)


@tool(args_schema=HostProcessStopInput)
def host_process_stop_request(pid: int, name: str, reason: str = '') -> str:
    """为停止宿主上的指定进程创建审批，不会立即执行。

    只接受精确 PID + 进程名；用于释放第三方应用/游戏/覆盖层占用的显存。
    工具会先从宿主快照核对 PID 与进程名，宿主 daemon 在执行前还会再次校验。
    系统关键进程（System、dwm、explorer、vmmemWSL、services、lsass 等）受保护，
    不会被停止；ComfyUI / llama.cpp 应优先用 host_service_control_request。
    """
    args = {'pid': int(pid), 'name': name.strip(), 'reason': reason}
    try:
        data = StewardHostSystemService.snapshot()
        system = data.get('system') or {}
        gpu_items = system.get('gpu_processes') or []
        top_items = system.get('top_processes') or []
        matches = [
            item for item in (*gpu_items, *top_items)
            if int(item.get('pid') or 0) == int(pid)
        ]
        if not matches:
            raise ValueError(f'当前宿主快照里没有 PID {pid}；先用 host_system_status 确认目标进程')
        actual_name = str(matches[0].get('name') or '')
        if actual_name.strip().lower().removesuffix('.exe') != name.strip().lower().removesuffix('.exe'):
            raise ValueError(f'PID {pid} 当前进程是「{actual_name}」，与请求的「{name}」不一致')
        gpu_mb = next(
            (item.get('local_mb') for item in gpu_items if int(item.get('pid') or 0) == int(pid)),
            None,
        )
        approval = StewardApprovalService.create(
            session_id=current_session_id(),
            tool_name='host_process_stop_request',
            args=args,
            summary=f'停止进程「{actual_name}」（PID {pid}）',
            details={
                'PID': pid,
                '进程': actual_name,
                'GPU 本地内存': f'{gpu_mb} MB' if gpu_mb is not None else '未在 GPU 占用列表',
                '理由': reason,
                '说明': '只停止该 PID；系统关键进程受保护，不会按进程名批量杀进程。',
            },
        )
        _emit_approval(approval)
        _audit('host_process_stop_request', args, f'创建进程停止审批: {actual_name} · PID {pid}', 'pending', 'write')
        return _json({
            'ok': True,
            'status': 'pending_approval',
            'approval': approval,
            'message': '审批已创建；用户批准后才会停止该进程。',
        })
    except Exception as exc:
        _audit('host_process_stop_request', args, f'进程停止审批失败: {exc}', 'error', 'write')
        return _err(exc)


STEWARD_TOOLS = [
    env_health,
    host_system_status,
    model_inventory,
    model_search,
    model_files,
    workflow_list,
    workflow_inspect,
    queue_status,
    logs_tail,
    prompt_craft_lookup,
    tag_lookup,
    cloud_engine_status,
    plugin_inventory,
    plugin_install_request,
    plugin_toggle_request,
    plugin_remove_request,
    skill_toggle_request,
    skill_remove_request,
    model_download_request,
    model_delete_request,
    file_ops,
    model_cover_set,
    workflow_register_request,
    workflow_rescan_request,
    config_update_request,
    host_service_control_request,
    host_process_stop_request,
]

_TOOL_META = {
    'env_health': ('read', '环境体检'),
    'host_system_status': ('read', '宿主系统快照'),
    'model_inventory': ('read', '模型盘点'),
    'model_search': ('read', '模型检索'),
    'model_files': ('read', '模型文件清单'),
    'workflow_list': ('read', '工作流列表'),
    'workflow_inspect': ('read', '工作流诊断'),
    'queue_status': ('read', '队列状态'),
    'logs_tail': ('read', '日志尾部'),
    'prompt_craft_lookup': ('read', '提示词工艺'),
    'tag_lookup': ('read', 'Danbooru 标签'),
    'cloud_engine_status': ('read', '云端引擎状态'),
    'plugin_inventory': ('read', '插件盘点'),
    'plugin_install_request': ('write', '安装插件'),
    'plugin_toggle_request': ('write', '启停插件'),
    'plugin_remove_request': ('write', '移除插件'),
    'skill_toggle_request': ('write', '启停技能'),
    'skill_remove_request': ('write', '删除技能'),
    'model_download_request': ('write', '下载模型'),
    'model_delete_request': ('write', '删除模型'),
    'file_ops': ('write', '全权文件管理'),
    'model_cover_set': ('write', '模型封面绑定'),
    'workflow_register_request': ('write', '注册工作流'),
    'workflow_rescan_request': ('write', '重扫工作流'),
    'config_update_request': ('write', '修改节点配置'),
    'host_service_control_request': ('write', '本地服务控制'),
    'host_process_stop_request': ('write', '停止宿主进程'),
}

WRITE_TOOL_NAMES = frozenset(
    name for name, (permission, _label) in _TOOL_META.items() if permission == 'write'
)

_EXECUTION_NOTE = '执行方式由当前 L-Port 权限设置决定：审批模式创建审批卡，完全模式直接执行。'
for _tool_obj in STEWARD_TOOLS:
    if _tool_obj.name in WRITE_TOOL_NAMES:
        _tool_obj.description = f'{(_tool_obj.description or "").rstrip()}\n{_EXECUTION_NOTE}'


def steward_tool_catalog() -> list[dict[str, Any]]:
    catalog = []
    for tool_obj in STEWARD_TOOLS:
        permission, label = _TOOL_META[tool_obj.name]
        schema = tool_obj.args_schema.model_json_schema() if tool_obj.args_schema else {}
        catalog.append({
            'name': tool_obj.name,
            'label': label,
            'permission': permission,
            'description': tool_obj.description,
            'args_schema': schema,
        })
    return catalog
