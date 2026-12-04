# backend/app/services/execution/runners/compiled_runner.py
from datetime import datetime, timezone
import uuid
import json
import threading

from src.core.extensions import db
from src.models.task_log import TaskLog
from src.models.config_model import GPUConfig
from src.models.workflow_template import WorkflowTemplate
from src.utils.logger import global_logger, get_task_logger
from src.utils.task_state_machine import TaskStateMachine
from src.services.workflow.workflow_analyzer import WorkflowAnalyzer
from src.domain.cluster.services.gpu_router import GPURouter
from src.application.task.task_executor_service import TaskExecutor
from src.infrastructure.adapters.engine import AdapterFactory
from src.services.media.image_service import ImageService
from src.application.task.task_execution_context import TaskExecutionContext

class CompiledTaskRunner:
    """
    负责执行现代模板 (TemplateEngine) 编译出的工作流

    职责:
    1. 接收已准备好的工作流和执行上下文
    2. 上传资产到 ComfyUI
    3. 调用 TaskExecutor.execute_with_failover 执行 (带故障迁移)
    4. 保存结果到数据库
    5. 异步打标和聚类
    """
    @staticmethod
    def execute(ctx: TaskExecutionContext):
        """
        执行模板工作流

        Args:
            ctx: 任务执行上下文,包含所有必要的参数

        Raises:
            Exception: 执行失败时抛出异常
        """
        task_log = get_task_logger(task_id=ctx.task_id)
        with ctx.app.app_context():
            task = db.session.get(TaskLog, ctx.task_id)
            if not task:
                raise ValueError(f"任务不存在: {ctx.task_id}")

            # 使用状态机进行原子化状态转换
            if not TaskStateMachine.transition_to_running(ctx.task_id):
                raise RuntimeError(f"任务 #{ctx.task_id} 状态转换失败，可能已被其他线程处理")

            try:
                # 使用 GPURouter 进行智能路由
                target_server = GPURouter.route_workflow(task, ctx.workflow, ctx.target_server)

                # 获取适配器并上传资产
                adapter = AdapterFactory.get_adapter(task.engine_type)
                comfy_filename = ctx.filename

                # ✅ BUG-103 修复：上传图片到 ComfyUI，但不盲覆盖
                # 图片文件名已经在 TaskScheduler 中通过 TemplateEngine.generate_workflow 按坐标注入
                if ctx.image_bytes and ctx.filename:
                    resp = adapter.upload_asset(ctx.image_bytes, ctx.filename, target_server)
                    comfy_filename = resp.get("name", ctx.filename)
                    task_log.info(f"📷 图片已上传到 ComfyUI: {comfy_filename}")

                client_id = str(uuid.uuid4())
                max_retries = ctx.app.config.get('TASK_MAX_RETRIES', 1)

                # ✅ 执行与容灾 (带故障迁移)
                result_data = TaskExecutor.execute_with_failover(
                    task, ctx.workflow, target_server, client_id, ctx.task_id,
                    ctx.app, ctx.progress_dict, max_retries,
                    image_bytes=ctx.image_bytes, image_filename=comfy_filename,
                    get_all_images=True
                )

                # 执行后检查任务是否已被取消（防止保存已取消任务的结果）
                if TaskStateMachine.is_task_cancelled(ctx.task_id):
                    task_log.info("任务已被取消，跳过结果保存")
                    return

                # 结果持久化
                if isinstance(result_data, list):
                    local_urls = [ImageService.save_image_bytes(b) for b in result_data]
                    image_url = ",".join(local_urls)
                    output_data = json.dumps({"type": "image", "images": local_urls})
                else:
                    image_url = ImageService.save_image_bytes(result_data)
                    output_data = json.dumps({"type": "image", "images": [image_url]})

                # 计算执行时间
                task = db.session.get(TaskLog, ctx.task_id)
                execution_time_ms = None
                if task and task.started_at:
                    started_at = task.started_at
                    completed_at = datetime.now(timezone.utc)

                    # 统一处理时区
                    if started_at.tzinfo is None:
                        started_at = started_at.replace(tzinfo=timezone.utc)
                    if completed_at.tzinfo is None:
                        completed_at = completed_at.replace(tzinfo=timezone.utc)

                    execution_time_ms = int((completed_at - started_at).total_seconds() * 1000)

                # 准备执行快照
                execution_snapshot = json.dumps({
                    "gpu_url": target_server,
                    "time_ms": execution_time_ms,
                    "template_id": ctx.template_id
                }, ensure_ascii=False)

                # 使用状态机进行原子化状态转换
                success = TaskStateMachine.transition_to_completed(
                    ctx.task_id,
                    image_url=image_url,
                    output_data=output_data,
                    execution_time_ms=execution_time_ms,
                    execution_snapshot=execution_snapshot
                )

                if not success:
                    raise RuntimeError(f"任务 #{ctx.task_id} 状态转换到 completed 失败")

                # 更新模板统计
                if ctx.template_id:
                    template = db.session.get(WorkflowTemplate, ctx.template_id)
                    if template:
                        template.success_count += 1
                        db.session.commit()

                task_log.info(f"✅ 任务执行成功 (耗时: {execution_time_ms}ms)")

            except Exception as e:
                db.session.rollback()
                task_log.error(f"❌ 编译工作流执行崩溃: {e}", exc_info=True)

                # 使用状态机进行原子化状态转换
                import traceback
                error_traceback = traceback.format_exc()
                success = TaskStateMachine.transition_to_failed(
                    ctx.task_id,
                    error_message=str(e),
                    error_traceback=error_traceback
                )

                if not success:
                    global_logger.error(f"FATAL: 无法更新任务 #{ctx.task_id} 失败状态至数据库!")

                raise
            finally:
                ctx.progress_dict.pop(ctx.task_id, None)
                final_task = db.session.get(TaskLog, ctx.task_id)
                if final_task and final_task.status == 'completed' and final_task.prompt:
                    threading.Thread(
                        target=WorkflowAnalyzer.async_tag_and_cluster,
                        args=(ctx.task_id, final_task.prompt, ctx.app)
                    ).start()