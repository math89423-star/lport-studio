"""工作流执行状态 API

提供 workflow_runs / node_runs / execution_events 查询和取消操作。
前端通过 run_id 恢复页面刷新后的管线执行状态。
"""

from flask import Blueprint, request, jsonify

from src.api.api_response import ok, fail, not_found, bad_request, created
from src.infrastructure.persistence.repositories.execution_repository import ExecutionRepository
from src.models.execution_models import WorkflowRunStatus
from src.utils.logger import global_logger

workflow_runs_bp = Blueprint('workflow_runs', __name__, url_prefix='/api/workflow-runs')

_repo = ExecutionRepository()


@workflow_runs_bp.route('/', strict_slashes=False, methods=['GET', 'OPTIONS'])
def list_runs():
    """列出最近的 workflow_runs（默认前 20 条）。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        limit = request.args.get('limit', 20, type=int)
        runs = _repo.list_recent_runs(limit)
        return ok([r.to_dict() for r in runs])
    except Exception as e:
        global_logger.error(f"获取 workflow runs 列表失败: {e}", exc_info=True)
        return fail(str(e))


@workflow_runs_bp.route('/<run_id>', methods=['GET', 'OPTIONS'])
def get_run(run_id):
    """获取单个 workflow_run 详情。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        run = _repo.get_workflow_run(run_id)
        if not run:
            return not_found('Workflow run not found')
        return ok(run.to_dict())
    except Exception as e:
        global_logger.error(f"获取 workflow run {run_id} 失败: {e}", exc_info=True)
        return fail(str(e))


@workflow_runs_bp.route('/<run_id>/nodes', methods=['GET', 'OPTIONS'])
def get_node_runs(run_id):
    """获取 workflow_run 的所有 node_runs。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        node_runs = _repo.get_node_runs(run_id)
        return ok([nr.to_dict() for nr in node_runs])
    except Exception as e:
        global_logger.error(f"获取 node runs {run_id} 失败: {e}", exc_info=True)
        return fail(str(e))


@workflow_runs_bp.route('/<run_id>/events', methods=['GET', 'OPTIONS'])
def get_events(run_id):
    """获取 workflow_run 的所有 execution_events。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        events = _repo.get_events(run_id)
        return ok([e.to_dict() for e in events])
    except Exception as e:
        global_logger.error(f"获取 events {run_id} 失败: {e}", exc_info=True)
        return fail(str(e))


@workflow_runs_bp.route('/<run_id>/cancel', methods=['POST', 'OPTIONS'])
def cancel_run(run_id):
    """取消 workflow_run — 标记 run 和所有 queued 节点。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        success = _repo.cancel_workflow_run(run_id)
        if not success:
            return not_found('Workflow run not found or already terminal')
        return ok({'status': 'cancelled'})
    except Exception as e:
        global_logger.error(f"取消 workflow run {run_id} 失败: {e}", exc_info=True)
        return fail(str(e))


# ── Phase 1+2: Breakpoints ──────────────────────────────────────────


@workflow_runs_bp.route('/<run_id>/breakpoints', methods=['GET', 'OPTIONS'])
def get_breakpoints(run_id):
    """获取 workflow_run 的所有活跃断点。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        bps = _repo.get_breakpoints(run_id)
        return ok([bp.to_dict() for bp in bps])
    except Exception as e:
        global_logger.error(f"获取断点失败 {run_id}: {e}", exc_info=True)
        return fail(str(e))


@workflow_runs_bp.route('/<run_id>/breakpoints', methods=['POST', 'OPTIONS'])
def create_breakpoint(run_id):
    """创建断点。

    Body: { "node_id": "...", "source": "user_manual", "gate_policy": "global_barrier" }
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    data = request.json or {}
    node_id = data.get('node_id')
    if not node_id:
        return bad_request('缺少 node_id')

    try:
        bp = _repo.create_breakpoint(
            run_id=run_id,
            node_id=node_id,
            source=data.get('source', 'user_manual'),
            gate_policy=data.get('gate_policy', 'global_barrier'),
        )
        return created(bp.to_dict())
    except Exception as e:
        global_logger.error(f"创建断点失败 {run_id}: {e}", exc_info=True)
        return fail(str(e))


@workflow_runs_bp.route('/<run_id>/breakpoints/<breakpoint_id>', methods=['DELETE', 'OPTIONS'])
def delete_breakpoint(run_id, breakpoint_id):
    """取消断点（软删除，设置 active=False）。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        success = _repo.deactivate_breakpoint(breakpoint_id)
        if not success:
            return not_found('Breakpoint not found')
        return ok({'id': breakpoint_id, 'active': False})
    except Exception as e:
        global_logger.error(f"取消断点失败 {breakpoint_id}: {e}", exc_info=True)
        return fail(str(e))


# ── Phase 1+2: Pause / Resume ───────────────────────────────────────


@workflow_runs_bp.route('/<run_id>/pause', methods=['POST', 'OPTIONS'])
def pause_run(run_id):
    """手动暂停 workflow_run。

    Body (可选): { "node_id": "...", "pause_reason": "user_manual" }
    如果指定 node_id，在当前节点执行完后暂停；否则立即暂停。
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    data = request.json or {}
    try:
        run = _repo.get_workflow_run(run_id)
        if not run:
            return not_found('Workflow run not found')
        if run.status != WorkflowRunStatus.RUNNING.value:
            return bad_request(f'Run 状态为 {run.status}，无法暂停',)

        paused_node = data.get('node_id', 'manual_pause')
        reason = data.get('pause_reason', 'user_manual')
        success = _repo.mark_run_paused(run_id, paused_at_node_id=paused_node, pause_reason=reason)
        if not success:
            return fail('暂停失败')

        return ok({'status': 'paused', 'run_id': run_id})
    except Exception as e:
        global_logger.error(f"暂停 run {run_id} 失败: {e}", exc_info=True)
        return fail(str(e))


@workflow_runs_bp.route('/<run_id>/resume', methods=['POST', 'OPTIONS'])
def resume_run(run_id):
    """续跑 paused 的 workflow_run。

    执行器从后台线程重新启动，继续执行下游节点。
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    data = request.json or {}
    try:
        run = _repo.get_workflow_run(run_id)
        if not run:
            return not_found('Workflow run not found')
        if run.status != WorkflowRunStatus.PAUSED.value:
            return bad_request(f'Run 状态为 {run.status}，不是 paused，无法续跑',)

        # base_revision 并发检查
        base_revision = data.get('base_revision')
        if base_revision is not None and run.revision != base_revision:
            return fail(f'Revision 冲突: 期望 {base_revision}, 实际 {run.revision}', 409)

        # Phase 7: force_rerender — 跳过 renderer 节点缓存，强制重跑 ComfyUI
        force_rerender = data.get('force_rerender', False)
        force_rerender_nodes = set(data.get('force_rerender_nodes', []))

        success = _repo.mark_run_resuming(run_id)
        if not success:
            return fail('续跑失败')

        # 在后台线程续跑 — 重新创建执行用例并从头执行（cache hit 跳过已完成节点）
        import asyncio
        import json as _json
        import threading
        from flask import current_app
        from src.infrastructure.persistence.repositories.plugin_repository_impl import (
            InMemoryPluginRepository,
        )
        from src.application.plugin.execute_pipeline_use_case import ExecutePipelineUseCase

        app = current_app._get_current_object()
        plugin_repo = InMemoryPluginRepository()

        def _resume_in_background():
            with app.app_context():
                try:
                    use_case = ExecutePipelineUseCase(plugin_repo, _repo)
                    nodes = _json.loads(run.nodes_json)
                    edges = _json.loads(run.edges_json)

                    # 查找 paused node 的下游节点
                    paused_node_id = run.paused_at_node_id
                    from src.domain.plugin.entities.pipeline import (
                        Pipeline, PipelineNode, PipelineEdge,
                    )
                    pipeline = Pipeline(
                        pipeline_id='resume',
                        nodes=[PipelineNode(id=n['id'], type=n['type'], data=n.get('data', {}))
                               for n in nodes],
                        edges=[PipelineEdge(from_node=e['from'], to_node=e['to'],
                                            source_handle=e.get('sourceHandle'),
                                            target_handle=e.get('targetHandle'))
                               for e in edges],
                    )

                    # 重新 prepare — 上游复用旧 checkpoint
                    prepared = asyncio.run(
                        use_case.prepare_rerun(
                            previous_run_id=run_id,
                            start_node_id=paused_node_id or '',
                            context={},
                        )
                    )
                    prepared['_flask_app'] = app
                    # Phase 7: 传递 force_rerender 配置
                    prepared['force_rerender'] = force_rerender
                    prepared['force_rerender_nodes'] = force_rerender_nodes
                    asyncio.run(use_case.execute_nodes(prepared))
                except Exception as exc:
                    global_logger.error(
                        f"续跑后台执行崩溃 run_id={run_id}: {exc}", exc_info=True
                    )
                    try:
                        _repo.transition_run_status(run_id, WorkflowRunStatus.FAILED)
                    except Exception:
                        pass

        threading.Thread(
            target=_resume_in_background, daemon=True, name=f"pipe-resume-{run_id[:8]}",
        ).start()

        return ok({'status': 'running', 'run_id': run_id})
    except Exception as e:
        global_logger.error(f"续跑 run {run_id} 失败: {e}", exc_info=True)
        return fail(str(e))


# ── Phase 3: Checkpoint Inspect / Edit / Rerun ───────────────────────


@workflow_runs_bp.route('/<run_id>/checkpoints/<node_id>', methods=['GET', 'OPTIONS'])
def inspect_checkpoint(run_id, node_id):
    """获取节点 checkpoint 详情，包含可编辑字段元信息和下游影响预览。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        use_case = EditCheckpointUseCase(_repo)
        result = use_case.inspect_checkpoint(run_id, node_id)
        if not result.get("found"):
            return not_found(f'Checkpoint not found for node {node_id} in run {run_id}',)
        return ok(result)
    except Exception as e:
        global_logger.error(f"获取 checkpoint 失败 {run_id}/{node_id}: {e}", exc_info=True)
        return fail(str(e))


@workflow_runs_bp.route('/<run_id>/checkpoints/<node_id>/edit', methods=['POST', 'OPTIONS'])
def edit_checkpoint(run_id, node_id):
    """编辑节点 checkpoint 输出。

    Body: {
      "edit_type": "edit_output",
      "patch": { "scene": "...", "positive_prompt": "..." },
      "base_revision": 12,
      "edit_reason": "user refined scene"
    }
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    data = request.json or {}
    try:
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        use_case = EditCheckpointUseCase(_repo)

        result = use_case.edit_checkpoint(
            run_id=run_id,
            node_id=node_id,
            edit_type=data.get('edit_type', 'edit_output'),
            patch=data.get('patch', {}),
            base_revision=data.get('base_revision', 0),
            edit_reason=data.get('edit_reason', ''),
        )

        if result.get("success"):
            return ok(result["data"])
        else:
            code = result.get("code", 400)
            return jsonify({
                'success': False,
                'error': result.get("error", "Edit failed"),
                **({"validation": result["validation"]} if "validation" in result else {}),
            }), code
    except Exception as e:
        global_logger.error(f"编辑 checkpoint 失败 {run_id}/{node_id}: {e}", exc_info=True)
        return fail(str(e))


@workflow_runs_bp.route('/<run_id>/checkpoints/<node_id>/rerun', methods=['POST', 'OPTIONS'])
def rerun_node(run_id, node_id):
    """重跑单个节点 + 下游。

    Body: {
      "base_revision": 12,
      "params_patch": { "seed": 123456, "steps": 28 }
    }
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    data = request.json or {}
    try:
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        use_case = EditCheckpointUseCase(_repo)

        result = use_case.rerun_node(
            run_id=run_id,
            node_id=node_id,
            base_revision=data.get('base_revision', 0),
            params_patch=data.get('params_patch'),
        )

        if result.get("success"):
            return ok(result["data"])
        else:
            return jsonify({
                'success': False,
                'error': result.get("error", "Rerun failed"),
            }), result.get("code", 400)
    except Exception as e:
        global_logger.error(f"重跑节点失败 {run_id}/{node_id}: {e}", exc_info=True)
        return fail(str(e))
