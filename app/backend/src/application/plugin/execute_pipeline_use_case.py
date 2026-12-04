# src/application/plugin/execute_pipeline_use_case.py
"""执行管线用例

L3: 所有节点执行状态通过 ExecutionRepository 持久化到
workflow_runs / node_runs / execution_events 三表。

两阶段执行：
- prepare() → 校验 + 创建 run → 立即返回 run_id（请求线程）
- execute_nodes() → 后台线程逐节点执行 → 持久化状态（前端轮询读取）
"""

import asyncio
from typing import Any, Dict, List, Optional

from src.domain.plugin.entities.pipeline import Pipeline, PipelineNode, PipelineEdge
from src.domain.plugin.repositories.plugin_repository import PluginRepository
from src.infrastructure.persistence.repositories.execution_repository import ExecutionRepository
from src.models.execution_models import WorkflowRunStatus
from src.utils.hash_service import compute_input_hash, compute_output_hash
from src.utils.logger import global_logger


class NodeCancelledError(Exception):
    """节点被用户中止 —— 与「节点失败」区分开（失败记 failure_reason，中止记 cancelled）。"""


class ExecutePipelineUseCase:
    """执行管线用例 — L3 可恢复执行内核。"""

    def __init__(self, plugin_repository: PluginRepository, exec_repo: ExecutionRepository):
        self._plugin_repository = plugin_repository
        self._exec_repo = exec_repo

    async def prepare(
        self,
        nodes: List[Dict[str, Any]],
        edges: List[Dict[str, Any]],
        context: Dict[str, Any],
        validate: bool = True,
    ) -> Dict[str, Any]:
        """Phase 1: 校验管线 + 创建 WorkflowRun + NodeRuns，立即返回 run_id。

        返回字典供 execute_nodes() 使用（进程内传递，非序列化）。

        validate=False：跳过"必须含 output/side_effect 节点"等图级校验，
        仅供跨仓编排跑**单个中间节点**（如 /api/pipeline/execute 带 validate=false
        跑蓝图发散/翻译链）。
        """
        if not nodes:
            raise ValueError("管线为空：至少需要一个节点")

        pipeline_nodes = [
            PipelineNode(id=n['id'], type=n['type'], data=n.get('data', {}))
            for n in nodes
        ]
        pipeline_edges = [
            PipelineEdge(
                from_node=e['from'],
                to_node=e['to'],
                source_handle=e.get('sourceHandle'),
                target_handle=e.get('targetHandle'),
            )
            for e in edges
        ]
        pipeline = Pipeline(
            pipeline_id=context.get('session_id', 'default'),
            nodes=pipeline_nodes,
            edges=pipeline_edges,
        )

        # 全局校验
        plugin_cache = self._validate_plugins_exist(pipeline)
        if validate:
            self._validate_has_output_node(pipeline, plugin_cache)
            self._validate_output_connected(pipeline, plugin_cache)
            self._validate_edge_compatibility(pipeline, plugin_cache)

        # 拓扑排序
        execution_order = pipeline.get_execution_order()

        # 创建 WorkflowRun + NodeRuns（L3：执行前持久化）
        run = self._exec_repo.create_workflow_run(nodes, edges)
        self._exec_repo.transition_run_status(run.id, WorkflowRunStatus.RUNNING)

        node_runs = self._exec_repo.get_node_runs(run.id)
        node_run_map: Dict[str, str] = {
            nr.node_id: nr.id for nr in node_runs
        }

        return {
            'run_id': run.id,
            'pipeline': pipeline,
            'execution_order': execution_order,
            'node_run_map': node_run_map,
            'plugin_cache': plugin_cache,
            'context': context,
        }

    async def execute_nodes(self, prepared: Dict[str, Any]) -> Dict[str, Any]:
        """Phase 2: 按拓扑序执行节点（后台线程调用），逐节点持久化状态。

        支持 rerun-from-node：prepopulated_node_ids 中的节点跳过执行，
        直接从 output_snapshot 取结果注入 node_outputs。
        """
        run_id: str = prepared['run_id']
        pipeline: Pipeline = prepared['pipeline']
        execution_order: List[str] = prepared['execution_order']
        node_run_map: Dict[str, str] = prepared['node_run_map']
        plugin_cache: Dict[str, Any] = prepared['plugin_cache']
        context: Dict[str, Any] = prepared.get('context', {})
        prepopulated_node_ids: set = prepared.get('prepopulated_node_ids', set())

        results: Dict[str, Any] = {}
        node_outputs: Dict[str, Dict[str, Any]] = {}

        try:
            for i, node_id in enumerate(execution_order):
                # 每轮顶部取消检查
                if self._exec_repo.is_cancelled(run_id):
                    for remaining_id in execution_order[i:]:
                        nr_id = node_run_map.get(remaining_id)
                        if nr_id:
                            self._exec_repo.skip_node(nr_id, "Workflow cancelled")
                    self._exec_repo.transition_run_status(run_id, WorkflowRunStatus.CANCELLED)
                    return {
                        'run_id': run_id,
                        'execution_order': execution_order,
                        'results': results,
                        'final_output': None,
                        'status': 'cancelled',
                    }

                # ── rerun-from-node: 上游预填充节点跳过执行 ──
                if node_id in prepopulated_node_ids:
                    nr_id = node_run_map.get(node_id)
                    if nr_id:
                        nr = self._exec_repo.get_node_run(nr_id)
                        if nr and nr.output_snapshot:
                            import json as _json
                            upstream_output = _json.loads(nr.output_snapshot) if isinstance(nr.output_snapshot, str) else nr.output_snapshot
                            node_outputs[node_id] = upstream_output
                            results[node_id] = {
                                'node_id': node_id,
                                'type': pipeline.get_node_by_id(node_id).type if pipeline.get_node_by_id(node_id) else '?',
                                'output': upstream_output,
                                'reused': True,
                            }
                    continue

                node = pipeline.get_node_by_id(node_id)
                if not node:
                    raise ValueError(f"节点不存在: {node_id}")

                plugin = plugin_cache[node.type]
                plugin_instance = plugin.create_instance()

                input_data: Dict[str, Any] = self._resolve_node_inputs(
                    node, pipeline, node_outputs,
                )

                nr_id = node_run_map.get(node_id)

                # ── Phase 2: 计算 input_hash + 缓存复用检查 ──
                upstream_hashes = self._collect_upstream_hashes(
                    node, pipeline, run_id, node_run_map,
                )
                params = node.data.get('params', {}) if node.data else {}
                input_hash = compute_input_hash(
                    node_id=node_id,
                    node_type=node.type,
                    resolved_inputs=input_data,
                    params=params,
                    upstream_hashes=upstream_hashes,
                )

                # 检查缓存命中（含 artifact 验证）
                if nr_id:
                    cached = self._exec_repo.find_valid_checkpoint(run_id, node_id, input_hash)
                    if cached and cached.output_snapshot:
                        # Phase 7: 验证 artifact 文件是否存在
                        if not prepared.get('force_rerender') or node_id not in (
                            prepared.get('force_rerender_nodes', set())
                        ):
                            if self._exec_repo.validate_artifact_exists(cached.id):
                                import json as _json
                                cached_output = (_json.loads(cached.output_snapshot)
                                                 if isinstance(cached.output_snapshot, str)
                                                 else cached.output_snapshot)
                                node_outputs[node_id] = cached_output
                                results[node_id] = {
                                    'node_id': node_id,
                                    'type': node.type,
                                    'output': cached_output,
                                    'cache_reused': True,
                                }
                                continue
                        # Artifact 丢失 → 标记 stale，重新执行
                        self._exec_repo.mark_node_stale(cached.id)

                if nr_id:
                    self._exec_repo.start_node(nr_id)

                flask_app = prepared.get('_flask_app')

                async def _exec():
                    if flask_app:
                        ctx = flask_app.app_context()
                        ctx.push()
                        try:
                            v = plugin_instance.validate_inputs(input_data)
                            return await plugin_instance.execute(v, context)
                        finally:
                            # 长 LLM 调用后 DB 连接可能已断，teardown 的 rollback
                            # 失败不能掩盖插件本身的原始异常（如 LLM 超时）。
                            try:
                                ctx.pop()
                            except Exception as _teardown_e:
                                try:
                                    from src.utils.logger import global_logger as _gl
                                    _gl.warning(f"⚠️ [API] app_context teardown 失败（已忽略保原错）: {_teardown_e}")
                                except Exception:
                                    pass
                                try:
                                    from src.core.extensions import db as _db
                                    _db.session.remove()
                                except Exception:
                                    pass
                    else:
                        v = plugin_instance.validate_inputs(input_data)
                        return await plugin_instance.execute(v, context)

                try:
                    output = await self._exec_cancellable(_exec(), run_id)
                    output_hash = compute_output_hash(output)
                    if nr_id:
                        self._exec_repo.complete_node_with_hash(
                            nr_id, output_snapshot=output,
                            input_hash=input_hash, output_hash=output_hash,
                        )
                except NodeCancelledError:
                    # 用户中止：节点标 cancelled，后续节点 skipped，run 标 cancelled。
                    # 正在跑的插件协程已被 cancel 掐断（LLM HTTP 请求随之断开）。
                    global_logger.info(f"🛑 [pipeline] 节点 {node_id} 已中止")
                    if nr_id:
                        self._exec_repo.cancel_node(nr_id, 'Cancelled by user')
                    for remaining_id in execution_order[i + 1:]:
                        skip_nr_id = node_run_map.get(remaining_id)
                        if skip_nr_id:
                            self._exec_repo.skip_node(skip_nr_id, 'Workflow cancelled')
                    self._exec_repo.transition_run_status(run_id, WorkflowRunStatus.CANCELLED)
                    return {
                        'run_id': run_id,
                        'execution_order': execution_order,
                        'results': results,
                        'final_output': None,
                        'status': 'cancelled',
                    }
                except Exception as e:
                    self._record_node_failure(nr_id, e)
                    for remaining_id in execution_order[i + 1:]:
                        skip_nr_id = node_run_map.get(remaining_id)
                        if skip_nr_id:
                            self._exec_repo.skip_node(skip_nr_id, f"Upstream node {node_id} failed")
                    self._exec_repo.transition_run_status(run_id, WorkflowRunStatus.FAILED)
                    raise

                node_outputs[node_id] = output
                results[node_id] = {
                    'node_id': node_id,
                    'type': node.type,
                    'output': output,
                    'input_hash': input_hash,
                    'output_hash': output_hash,
                }

                # ── Phase 2+5: 断点检查（user_manual + node_requested） ──
                pause_reason = self._check_pause_condition(run_id, node_id, output)
                if pause_reason:
                    if nr_id:
                        self._exec_repo.mark_node_paused(nr_id)
                    self._exec_repo.mark_run_paused(
                        run_id, paused_at_node_id=node_id, pause_reason=pause_reason,
                    )
                    return {
                        'run_id': run_id,
                        'execution_order': execution_order,
                        'results': results,
                        'final_output': None,
                        'status': 'paused',
                        'paused_at_node_id': node_id,
                        'pause_reason': pause_reason,
                    }

            self._exec_repo.transition_run_status(run_id, WorkflowRunStatus.COMPLETED)

        except Exception:
            self._exec_repo.transition_run_status(run_id, WorkflowRunStatus.FAILED)
            raise

        last_output_id = next(
            (nid for nid in reversed(execution_order)
             if self._get_node_role(pipeline.get_node_by_id(nid).type, plugin_cache) == "output"),
            execution_order[-1] if execution_order else None,
        )

        return {
            'run_id': run_id,
            'execution_order': execution_order,
            'results': results,
            'final_output': node_outputs.get(last_output_id) if last_output_id else None,
            'status': 'completed',
        }

    async def _exec_cancellable(self, coro, run_id: str, poll_s: float = 0.4):
        """跑一个节点，期间轮询取消标志 —— 用户中止就掐断正在跑的协程。

        插件里发出的是异步 httpx 请求，协程被 cancel 后请求随之断开
        （额度不再继续烧，节点不会再拖到超时）。取消标志查 DB 而不是内存：
        gunicorn 多 worker 下 cancel 请求可能落到另一个 worker，只有 DB 跨进程可靠。

        插件内部的 except Exception 捕不到 CancelledError（它继承 BaseException），
        所以取消信号能一路传到节点层。
        """
        try:
            task = asyncio.ensure_future(coro)
        except Exception:
            # ensure_future 失败（比如传进来的不是 awaitable）→ 关掉 coroutine，
            # 否则运行结束时会刷 "coroutine was never awaited" 警告
            close = getattr(coro, 'close', None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass
            raise
        try:
            while True:
                await asyncio.wait({task}, timeout=poll_s)
                if task.done():
                    return task.result()
                try:
                    cancelled = self._exec_repo.is_cancelled(run_id)
                except Exception:
                    # 取消检查是尽力而为：DB 抖一下不该把正在跑的节点搞挂
                    cancelled = False
                if cancelled:
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass
                    except Exception:
                        # 取消时插件抛别的异常也照旧算中止（原异常不掩盖中止语义）
                        pass
                    raise NodeCancelledError('节点已中止')
        except asyncio.CancelledError:
            # 整个 run 在 asyncio 层被取消 → 子 task 一并停掉，别留孤儿协程
            task.cancel()
            raise

    async def prepare_rerun(
        self,
        previous_run_id: str,
        start_node_id: str,
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        """准备 rerun-from-node：从 start_node_id 重跑下游，上游复用旧 run 快照。

        §6A 检查点重入——新建 run + 上游 output_snapshot 复用 + 只跑下游。
        返回字典供 execute_nodes() 使用（与 prepare() 同格式）。
        """
        import json as _json

        # 1. 加载上一 run
        prev_run = self._exec_repo.get_workflow_run(previous_run_id)
        if not prev_run:
            raise ValueError(f"上一 run 不存在: {previous_run_id}")
        if prev_run.status not in (WorkflowRunStatus.COMPLETED.value,):
            raise ValueError(
                f"上一 run 未完成 (status={prev_run.status})，不能作为 rerun 起点"
            )

        prev_nodes = _json.loads(prev_run.nodes_json)
        prev_edges = _json.loads(prev_run.edges_json)
        prev_node_runs = self._exec_repo.get_node_runs(previous_run_id)
        prev_outputs: Dict[str, dict] = {}
        for nr in prev_node_runs:
            if nr.output_snapshot:
                prev_outputs[nr.node_id] = (
                    _json.loads(nr.output_snapshot) if isinstance(nr.output_snapshot, str)
                    else nr.output_snapshot
                )

        # 2. 构建新管线（复用旧 nodes/edges）
        pipeline_nodes = [
            PipelineNode(id=n['id'], type=n['type'], data=n.get('data', {}))
            for n in prev_nodes
        ]
        pipeline_edges = [
            PipelineEdge(
                from_node=e['from'], to_node=e['to'],
                source_handle=e.get('sourceHandle'),
                target_handle=e.get('targetHandle'),
            )
            for e in prev_edges
        ]
        pipeline = Pipeline(
            pipeline_id=context.get('session_id', 'default'),
            nodes=pipeline_nodes,
            edges=pipeline_edges,
        )

        # 3. 校验
        plugin_cache = self._validate_plugins_exist(pipeline)
        self._validate_has_output_node(pipeline, plugin_cache)
        self._validate_output_connected(pipeline, plugin_cache)
        self._validate_edge_compatibility(pipeline, plugin_cache)

        execution_order = pipeline.get_execution_order()

        # 4. 护栏：start_node_id 不得早于被修改的最上游节点
        #    （此处做拓扑校验：start_node 必须在管线中，且不能是第一个节点的上游）
        if start_node_id not in {n.id for n in pipeline_nodes}:
            raise ValueError(f"start_node_id 不在管线中: {start_node_id}")
        if start_node_id not in execution_order:
            raise ValueError(f"start_node_id 不在执行序中: {start_node_id}")

        # 5. 用 nx.descendants 确定上游/下游范围
        upstream_ids = set(
            nid for nid in execution_order
            if nid not in pipeline.get_downstream_nodes(start_node_id) and nid != start_node_id
        )
        downstream_ids = set(pipeline.get_downstream_nodes(start_node_id)) | {start_node_id}

        # 6. 创建新 run
        run = self._exec_repo.create_workflow_run(prev_nodes, prev_edges)
        self._exec_repo.transition_run_status(run.id, WorkflowRunStatus.RUNNING)

        node_runs = self._exec_repo.get_node_runs(run.id)
        node_run_map: Dict[str, str] = {nr.node_id: nr.id for nr in node_runs}

        # 7. 上游节点预填充（复用旧 run output_snapshot）
        prepopulated_node_ids: set = set()
        for nid in upstream_ids:
            nr_id = node_run_map.get(nid)
            if nr_id and nid in prev_outputs:
                self._exec_repo.prepopulate_node(nr_id, prev_outputs[nid])
                prepopulated_node_ids.add(nid)

        # 8. start_node 的 HumanEdits 回灌 (§6A.6)：
        #    从旧 run 的 start_node input_snapshot 提取 human_edits，
        #    注入新 run 的 start_node node.data，确保重跑时 HumanEdits 不丢失。
        for nr in prev_node_runs:
            if nr.node_id == start_node_id and nr.input_snapshot:
                prev_input = (
                    _json.loads(nr.input_snapshot) if isinstance(nr.input_snapshot, str)
                    else nr.input_snapshot
                )
                prev_human_edits = prev_input.get("human_edits") if isinstance(prev_input, dict) else None
                if prev_human_edits:
                    start_node = pipeline.get_node_by_id(start_node_id)
                    if start_node:
                        start_node.data["human_edits"] = prev_human_edits

        return {
            'run_id': run.id,
            'pipeline': pipeline,
            'execution_order': execution_order,
            'node_run_map': node_run_map,
            'plugin_cache': plugin_cache,
            'context': context,
            'prepopulated_node_ids': prepopulated_node_ids,
            'downstream_ids': downstream_ids,
        }

    def _collect_upstream_hashes(
        self,
        node: PipelineNode,
        pipeline: Pipeline,
        run_id: str,
        node_run_map: Dict[str, str],
    ) -> List[Dict[str, Any]]:
        """收集上游节点的 output_hash，用于 input_hash 计算。"""
        upstream: List[Dict[str, Any]] = []
        for edge in pipeline.get_incoming_edges(node.id):
            upstream_nr_id = node_run_map.get(edge.from_node)
            if upstream_nr_id:
                upstream_nr = self._exec_repo.get_node_run(upstream_nr_id)
                if upstream_nr and upstream_nr.output_hash:
                    upstream.append({
                        "upstream_node_id": edge.from_node,
                        "output_hash": upstream_nr.output_hash,
                    })
        return upstream

    def _check_pause_condition(
        self, run_id: str, node_id: str, output: Dict[str, Any],
    ) -> Optional[str]:
        """检查是否需要暂停，返回 pause_reason 或 None。

        两种触发源:
        1. user_manual: DB 中有活跃断点
        2. node_requested: 节点输出中包含 control_request.request_pause=true
           （如 Node R 检测到 ambiguous resolution）
        """
        # 检查 DB 断点（user_manual）
        breakpoints = self._exec_repo.get_active_breakpoints_for_node(run_id, node_id)
        if breakpoints:
            return "user_manual"

        # 检查节点输出的 control_request（node_requested, §11.2）
        control = output.get("control_request") if isinstance(output, dict) else None
        if isinstance(control, dict) and control.get("request_pause") is True:
            reason = control.get("reason", "node_requested")
            # 创建 transient breakpoint（run 范围）
            try:
                self._exec_repo.create_breakpoint(
                    run_id=run_id,
                    node_id=node_id,
                    source="node_requested",
                    gate_policy="global_barrier",
                )
            except Exception:
                pass  # 断点创建失败不阻塞暂停逻辑
            return f"node_requested:{reason}"

        return None

    def _record_node_failure(self, node_run_id: str, error: Exception) -> None:
        """将异常映射为 node_run 错误记录，支持 CloudEngineError 结构化字段。"""
        if not node_run_id:
            return
        try:
            from src.infrastructure.http import CloudEngineError
            if isinstance(error, CloudEngineError):
                self._exec_repo.fail_node(
                    node_run_id,
                    error_code=error.code.value,
                    failure_reason=str(error),
                    retryable=error.retryable,
                )
            else:
                self._exec_repo.fail_node(
                    node_run_id,
                    error_code="UNKNOWN",
                    failure_reason=str(error),
                    retryable=False,
                )
        except Exception:
            pass  # 失败记录本身不应阻断异常传播

    # ------------------------------------------------------------------
    # 以下方法完全不变
    # ------------------------------------------------------------------

    def _validate_plugins_exist(self, pipeline: Pipeline) -> Dict[str, Any]:
        cache: Dict[str, Any] = {}
        missing: List[str] = []
        for node in pipeline.nodes:
            if node.type in cache:
                continue
            plugin = self._plugin_repository.find_by_name(node.type)
            if plugin is None:
                missing.append(node.type)
                continue
            cache[node.type] = plugin
        if missing:
            raise ValueError(f"以下插件未注册: {sorted(set(missing))}")
        return cache

    def _get_node_role(self, node_type: str, plugin_cache: Dict[str, Any]) -> str:
        """从插件 Manifest 读取节点角色（input/process/output/side_effect）。"""
        plugin = plugin_cache.get(node_type)
        if plugin is None:
            return "process"
        meta = getattr(plugin, 'metadata', None)
        if meta is None:
            return "process"
        if hasattr(meta, 'role'):
            return meta.role
        return getattr(meta, 'role', 'process')

    def _validate_has_output_node(self, pipeline: Pipeline, plugin_cache: Dict[str, Any]) -> None:
        has_terminal = any(
            self._get_node_role(n.type, plugin_cache) in ("output", "side_effect")
            for n in pipeline.nodes
        )
        if not has_terminal:
            raise ValueError("管线必须至少包含一个 output 或 side_effect 节点")

    def _validate_output_connected(self, pipeline: Pipeline, plugin_cache: Dict[str, Any]) -> None:
        dangling: List[str] = []
        for node in pipeline.nodes:
            if self._get_node_role(node.type, plugin_cache) != "output":
                continue
            if not pipeline.get_incoming_edges(node.id):
                dangling.append(node.id)
        if dangling:
            raise ValueError(
                f"以下输出节点没有上游连线，无法获取数据: {dangling}"
            )

    def _validate_edge_compatibility(self, pipeline: Pipeline, plugin_cache: Dict[str, Any]) -> None:
        port_by_key_cache: Dict[str, tuple] = {}

        def _get_ports_by_key(plugin_type: str):
            """Return (in_by_key: Dict[str,str], out_by_key: Dict[str,str]) keyed by port name."""
            if plugin_type in port_by_key_cache:
                return port_by_key_cache[plugin_type]
            plugin = plugin_cache[plugin_type]
            try:
                instance = plugin.plugin_class()
                in_props = instance.get_input_schema().model_json_schema().get('properties', {})
                out_props = instance.get_output_schema().model_json_schema().get('properties', {})
            except Exception:
                in_props, out_props = {}, {}
            in_by_key = {k: self._resolve_port_type(p) for k, p in in_props.items()}
            out_by_key = {k: self._resolve_port_type(p) for k, p in out_props.items()}
            port_by_key_cache[plugin_type] = (in_by_key, out_by_key)
            return in_by_key, out_by_key

        for edge in pipeline.edges:
            src_node = pipeline.get_node_by_id(edge.from_node)
            dst_node = pipeline.get_node_by_id(edge.to_node)
            if not src_node or not dst_node:
                continue

            _, src_outs = _get_ports_by_key(src_node.type)
            dst_ins, _ = _get_ports_by_key(dst_node.type)

            if not edge.source_handle or not edge.target_handle:
                raise ValueError(
                    f"边 {edge.from_node}→{edge.to_node} 未指定 sourceHandle/targetHandle"
                )

            src_t = src_outs.get(edge.source_handle)
            dst_t = dst_ins.get(edge.target_handle)
            if src_t is None:
                raise ValueError(
                    f"边 {edge.from_node}.{edge.source_handle} 引用了未声明的输出端口 "
                    f"(可用: {list(src_outs.keys())})"
                )
            if dst_t is None:
                raise ValueError(
                    f"边 {edge.to_node}.{edge.target_handle} 引用了未声明的输入端口 "
                    f"(可用: {list(dst_ins.keys())})"
                )
            if not self._compatible(src_t, dst_t):
                raise ValueError(
                    f"边 {edge.from_node}.{edge.source_handle}({src_t}) → "
                    f"{edge.to_node}.{edge.target_handle}({dst_t}) 端口类型不兼容"
                )

    @staticmethod
    def _resolve_port_type(prop: Dict[str, Any]) -> str:
        return (prop.get('portType') or prop.get('type') or 'any').lower()

    @staticmethod
    def _compatible(src_type: str, dst_type: str) -> bool:
        import sys
        from pathlib import Path

        backend_src = Path(__file__).parent.parent.parent
        if str(backend_src) not in sys.path:
            sys.path.insert(0, str(backend_src))

        from domain.plugin.datatypes import is_compatible, resolve_type_alias

        src_resolved = resolve_type_alias(src_type)
        dst_resolved = resolve_type_alias(dst_type)

        return is_compatible(src_resolved, dst_resolved)

    def _resolve_node_inputs(
        self,
        node: PipelineNode,
        pipeline: Pipeline,
        node_outputs: Dict[str, Dict[str, Any]],
    ) -> Dict[str, Any]:
        # 1. Start with user pre-filled values from node data
        input_data: Dict[str, Any] = dict(node.data or {})

        # 2. Edge values override data — connected means "use upstream output"
        for edge in pipeline.get_incoming_edges(node.id):
            prev_output = node_outputs.get(edge.from_node)
            if not prev_output:
                continue
            # handle presence is guaranteed by _validate_edge_compatibility
            source_value = prev_output.get(edge.source_handle)
            if source_value is None:
                continue
            input_data[edge.target_handle] = source_value

        return input_data
