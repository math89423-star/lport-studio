# backend/app/services/execution/runners/legacy_runner.py
from datetime import datetime, timezone, UTC
import uuid
import json
import threading

from src.core.extensions import db
from src.core.sandbox import PhysicalSandbox       
from src.models.task_log import TaskLog
from src.models.config_model import GPUConfig
from src.utils.json_parser import WorkflowParser
from src.utils.logger import global_logger, get_task_logger
from src.utils.task_state_machine import TaskStateMachine
from src.services.workflow.workflow_analyzer import WorkflowAnalyzer
from src.domain.cluster.services.gpu_router import GPURouter
from src.application.task.task_executor_service import TaskExecutor
from src.infrastructure.adapters.engine import AdapterFactory
from src.services.media.image_service import ImageService

class LegacyTaskRunner:
    """
    向后兼容的硬编码工作流执行器 (txt2img, img2img, custom_workflow等)
    """
    @staticmethod
    def _is_cancelled(task):
        return TaskStateMachine.is_task_cancelled(task.id)

    @classmethod
    def execute(cls, task_id, task_params, image_bytes, filename, app, progress_dict):
        task_log = get_task_logger(task_id=task_id)
        with app.app_context():
            task = db.session.get(TaskLog, task_id)
            if not task: return
            
            if not TaskStateMachine.transition_to_running(task_id):
                raise RuntimeError(f"任务 #{task_id} 状态转换失败，可能已被其他线程处理")

            try:
                gpu_id = task_params.get('gpu_id')
                if gpu_id == -1 or str(gpu_id).lower() == 'auto' or not gpu_id:
                    gpu_cfg = GPUConfig.query.filter_by(is_active=True).first()
                else:
                    gpu_cfg = GPUConfig.query.get(gpu_id)

                if not gpu_cfg:
                    raise Exception("调度失败：系统中未配置或未激活任何 GPU 算力节点！")
                
                target_server = gpu_cfg.url
                task_type = task_params.get('task_type', 'txt2img')
                adapter = AdapterFactory.get_adapter(task.engine_type)
                
                client_id = str(uuid.uuid4())
                max_retries = app.config.get('TASK_MAX_RETRIES', 1)

                # 💡 策略路由分发
                if task_type == 'custom_workflow':
                    cls._run_custom(task, task_params, target_server, image_bytes, filename, adapter, client_id, max_retries, app, progress_dict)
                elif task_type == 'txt2img':
                    cls._run_txt2img(task, task_params, target_server, image_bytes, filename, client_id, max_retries, app, progress_dict)
                elif task_type == 'img2img':
                    cls._run_img2img(task, task_params, target_server, image_bytes, filename, adapter, client_id, max_retries, app, progress_dict)
                elif task_type == 'upscale':
                    cls._run_upscale(task, task_params, target_server, image_bytes, filename, adapter, client_id, max_retries, app, progress_dict)
                elif task_type == 'preprocess':
                    cls._run_preprocess(task, task_params, target_server, image_bytes, filename, adapter, client_id, max_retries, app, progress_dict)
                else:
                    raise Exception(f"未知的任务类型: {task_type}")

            except Exception as e:
                db.session.rollback()
                error_msg = str(e)
                task_log.error(f"❌ 任务在遗留渲染执行管线中崩溃: {error_msg}", exc_info=True)
                cls._mark_failed(task_id, error_msg)
            finally:
                progress_dict.pop(task_id, None)
                final_task = db.session.get(TaskLog, task_id)
                if final_task and final_task.status == 'completed' and final_task.prompt:
                    threading.Thread(
                        target=WorkflowAnalyzer.async_tag_and_cluster,
                        args=(task_id, final_task.prompt, app)
                    ).start()

    # ========================== 具体执行策略 ==========================

    @classmethod
    def _run_txt2img(cls, task, params, server, img_bytes, filename, client_id, retries, app, progress):
        workflow = WorkflowParser.load_template("Txt2Img-Core.json")
        workflow = WorkflowParser.inject_txt2img_params(workflow, params)
        server = GPURouter.route_workflow(task, workflow, server)
        
        if cls._is_cancelled(task): return
        workflow = PhysicalSandbox.enforce_circuit_breaker(workflow)
        
        result_bytes = TaskExecutor.execute_with_failover(
            task, workflow, server, client_id, task.id, app, progress, retries, image_bytes=img_bytes, image_filename=filename
        )
        local_url = ImageService.save_image_bytes(result_bytes)
        cls._finalize_task(task, local_url, workflow, server)

    @classmethod
    def _run_img2img(cls, task, params, server, img_bytes, filename, adapter, client_id, retries, app, progress):
        workflow_main = WorkflowParser.load_template("Img2Img-Core.json")
        server = GPURouter.route_workflow(task, workflow_main, server)
        
        workflow_prep = WorkflowParser.load_template("ContorlNet-Process.json")
        workflow_prep = WorkflowParser.inject_preprocess_params(workflow_prep, params)
        
        actual_name = filename
        if img_bytes and filename:
            actual_name = adapter.upload_asset(img_bytes, filename, server).get("name", filename)
            
        if cls._is_cancelled(task): return
        workflow_prep = PhysicalSandbox.enforce_circuit_breaker(workflow_prep)
        
        prep_res = TaskExecutor.execute_with_failover(
            task, workflow_prep, server, client_id, task.id, app, progress, retries, image_bytes=img_bytes, image_filename=actual_name
        )
        ImageService.save_image_bytes(prep_res, prefix="prep_")

        if cls._is_cancelled(task): return
        workflow = PhysicalSandbox.enforce_circuit_breaker(workflow_main)
        final_img = TaskExecutor.execute_with_failover(
            task, workflow, server, client_id, task.id, app, progress, retries, image_bytes=img_bytes, image_filename=actual_name
        )
        cls._finalize_task(task, ImageService.save_image_bytes(final_img), workflow_main, server)

    @classmethod
    def _run_custom(cls, task, params, server, img_bytes, filename, adapter, client_id, retries, app, progress):
        # TaskService 会把 custom_workflow_data 从参数面单中剥离，单独存进
        # task.workflow_data；兼容从 params 读取的旧调用方。
        workflow = params.get('custom_workflow_data')
        if not workflow or not isinstance(workflow, dict):
            raw_workflow = getattr(task, 'workflow_data', None)
            if raw_workflow:
                try:
                    workflow = json.loads(raw_workflow) if isinstance(raw_workflow, str) else raw_workflow
                except (TypeError, ValueError) as exc:
                    raise Exception(f"无效的 Custom Workflow 数据: {exc}") from exc
        if not workflow or not isinstance(workflow, dict): raise Exception("无效的 Custom Workflow 数据")

        server = GPURouter.route_workflow(task, workflow, server)
        actual_name = filename
        if img_bytes and filename:
            actual_name = adapter.upload_asset(img_bytes, filename, server).get("name", filename)
            # 🔧 BUG-103 修复：不再盲遍历，而是通过 TaskExecutor 的 image_filename 参数传递
            # TaskExecutor 会在执行前注入到 workflow 中

        if cls._is_cancelled(task): return
        workflow = PhysicalSandbox.enforce_circuit_breaker(workflow)
        res = TaskExecutor.execute_with_failover(task, workflow, server, client_id, task.id, app, progress, retries, image_bytes=img_bytes, image_filename=actual_name)
        cls._finalize_task(task, ImageService.save_image_bytes(res), workflow, server)

    @classmethod
    def _run_upscale(cls, task, params, server, img_bytes, filename, adapter, client_id, retries, app, progress):
        workflow = WorkflowParser.load_template("Pixel-Upscale.json")
        workflow = WorkflowParser.inject_upscale_params(workflow, params)
        server = GPURouter.route_workflow(task, workflow, server)

        actual_name = filename
        if img_bytes and filename:
            actual_name = adapter.upload_asset(img_bytes, filename, server).get("name", filename)

        params['image_filename'] = actual_name
        workflow = WorkflowParser.inject_upscale_params(workflow, params)

        if cls._is_cancelled(task): return
        workflow = PhysicalSandbox.enforce_circuit_breaker(workflow)
        res = TaskExecutor.execute_with_failover(task, workflow, server, client_id, task.id, app, progress, retries, image_bytes=img_bytes, image_filename=actual_name)
        cls._finalize_task(task, ImageService.save_image_bytes(res), workflow, server)

    @classmethod
    def _run_preprocess(cls, task, params, server, img_bytes, filename, adapter, client_id, retries, app, progress):
        workflow = WorkflowParser.load_template("ContorlNet-Process.json")
        workflow = WorkflowParser.inject_preprocess_params(workflow, params)
        server = GPURouter.route_workflow(task, workflow, server)

        actual_name = filename
        if img_bytes and filename:
            actual_name = adapter.upload_asset(img_bytes, filename, server).get("name", filename)

        params['image_filename'] = actual_name
        workflow = WorkflowParser.inject_preprocess_params(workflow, params)
        
        if cls._is_cancelled(task): return
        workflow = PhysicalSandbox.enforce_circuit_breaker(workflow)
        res_data = TaskExecutor.execute_with_failover(task, workflow, server, client_id, task.id, app, progress, retries, image_bytes=img_bytes, image_filename=actual_name, get_all_images=True)
        
        urls = [ImageService.save_image_bytes(b) for b in res_data] if isinstance(res_data, list) else [ImageService.save_image_bytes(res_data)]
        cls._finalize_task(task, ",".join(urls), workflow, server, url_list=urls)

    # ========================== 辅助收尾 ==========================

    @classmethod
    def _finalize_task(cls, task, main_url, workflow, server, url_list=None):
        # 执行后再次检查是否已被取消（防止执行期间用户取消导致结果被保存）
        if cls._is_cancelled(task):
            global_logger.info(f"🚫 任务 #{task.id} 已被取消，跳过结果保存")
            return

        try:
            assets = WorkflowAnalyzer.extract_required_assets(workflow)
            if assets["checkpoints"]: task.base_model = list(assets["checkpoints"])[0]
        except Exception: pass

        output_data = json.dumps({"type": "image", "images": url_list or [main_url]})
        snapshot = json.dumps({"gpu_url": server, "final_workflow": workflow}, ensure_ascii=False)

        TaskStateMachine.transition_to_completed(
            task.id,
            image_url=main_url,
            output_data=output_data,
            execution_snapshot=snapshot,
        )

    @classmethod
    def _mark_failed(cls, task_id, error_msg):
        TaskStateMachine.transition_to_failed(task_id, error_message=error_msg)