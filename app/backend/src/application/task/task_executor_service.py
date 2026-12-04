# application/task/task_executor_service.py
import threading
import urllib.error
from src.domain.cluster.services.gpu_router import GPURouter
from src.services.workflow.workflow_analyzer import WorkflowAnalyzer
from src.infrastructure.adapters.engine import AdapterFactory
from src.infrastructure.deployment import get_deployment_context
from src.infrastructure.observability import trace_span
from src.core.extensions import db
from src.utils.logger import get_task_logger
from src.models.task_log import TaskLog

class TaskExecutor:
    """
    任务执行器（应用服务）

    职责：
    - 执行任务到引擎节点
    - 支持故障转移和自动重试
    - 支持双模式部署（Desktop/Server）
    """
    MAX_AGENT_HEALING_RETRIES = 3

    @staticmethod
    @trace_span("execute_on_engine", attributes={"layer": "application"})
    def execute_on_engine(adapter, payload, target_server, client_id, task_id, timeout=300, get_all_images=False):
        task = db.session.get(TaskLog, task_id)
        try:
            # 盲投载荷
            remote_task_id = adapter.submit_task(payload, target_server, client_id)
            if not remote_task_id:
                raise Exception("提交任务失败：引擎未返回 task_id")
            
            # 获取结果
            return adapter.fetch_result(remote_task_id, target_server, timeout=timeout, get_all=get_all_images)
            
        except (urllib.error.URLError, ConnectionRefusedError, OSError) as e:
            raise ConnectionError(f"计算节点通信失败 ({target_server}): {e}") from e
        except Exception as e:
            if "超时" in str(e) or "timeout" in str(e).lower():
                err_msg = str(e)
                # 提取 provider 名和 endpoint
                provider_hint = ""
                if "[GptImageProvider]" in err_msg:
                    provider_hint = " (GPT-Image API)"
                elif "[FluxProvider]" in err_msg:
                    provider_hint = " (Flux API)"
                get_task_logger(task_id).error("任务超时，向节点 %s 发送强行中断熔断信号", target_server)
                adapter.interrupt(target_server)
                # 不在此处调用 transition_to_failed：
                # 上层 runner (CloudRunner/CompiledTaskRunner) 的 except 块会统一处理失败状态，
                # 这里过早调用会导致任务在重试逻辑中被删除。
                raise ConnectionError(f"节点执行超时，视为断连并强制中断{provider_hint} ({target_server}): {e}") from e
            raise e

    @staticmethod
    @trace_span("execute_with_failover", attributes={"layer": "application"})
    def execute_with_failover(
        task, payload, target_server, client_id, task_id,
        app, task_progress_dict, max_retries=1,
        image_bytes=None, image_filename=None, get_all_images=False
    ):
        """
        执行任务并支持故障转移

        支持双模式：
        - Desktop 模式：本地执行，max_retries=1（无故障转移）
        - Server 模式：集群执行，max_retries 根据配置（支持故障转移）
        """
        context = get_deployment_context()

        # Desktop 模式：简化重试逻辑
        if not context.is_cluster_mode():
            max_retries = 1
            get_task_logger(task_id).info("📍 [TaskExecutor] Desktop 模式：本地执行，无故障转移")
        else:
            get_task_logger(task_id).info("🌐 [TaskExecutor] Server 模式：集群执行，支持故障转移")

        failed_gpu_ids = []
        current_server = target_server
        task_log = get_task_logger(task_id=task_id)
        
        physical_attempts = 0
        current_payload = payload

        while True:
            # 动态获取该运单要求的引擎适配器
            adapter = AdapterFactory.get_adapter(task.engine_type)
            
            stop_ws_event = threading.Event()
            ws_thread = threading.Thread(
                target=adapter.listen_progress,
                args=(current_server, client_id, task_id, task_progress_dict, stop_ws_event),   
                daemon=True
            )
            ws_thread.start()
            
            try:
                result = TaskExecutor.execute_on_engine(
                    adapter, current_payload, current_server, client_id, task_id, get_all_images=get_all_images
                )
                stop_ws_event.set() 
                return result
                
            except ConnectionError as e:
                stop_ws_event.set()
                task_log.warning(f"⚠️ 节点断连或被硬中断 ({current_server})")
                physical_attempts += 1 
                
                if task.gpu_id and task.gpu_id > 0:
                    failed_gpu_ids.append(task.gpu_id)
                
                if physical_attempts > max_retries: 
                    raise Exception(f"任务失败：所有候选节点均不可达或均超时。已排除: {failed_gpu_ids}")
                
                task_log.info(f"🔄 触发物理故障迁移：重新寻找可用节点...")
                try:
                    # 如果是画图引擎，保留资产拓扑分析能力
                    required_assets = {}
                    if task.engine_type == 'comfyui':
                        required_assets = WorkflowAnalyzer.extract_required_assets(current_payload)
                        
                    new_gpu = GPURouter.find_best_gpu(required_assets, task_id=task_id, exclude_gpu_ids=failed_gpu_ids)
                    current_server = new_gpu.url
                    
                    if image_bytes and image_filename:
                        try:
                            adapter.upload_asset(image_bytes, image_filename, current_server)
                        except Exception as upload_err:
                            task_log.warning(f"⚠️ 前置资产重传失败: {upload_err}")
                            
                    task.gpu_id = new_gpu.id
                    db.session.commit()
                except ValueError as route_err:
                    raise Exception(f"故障迁移失败：{route_err}") from e
                
            except Exception as e:
                stop_ws_event.set()
                # 🩺 Healer Agent 自愈机制（Phase 5 前暂不实装）
                # 当前直接抛出异常，避免误导性的计数器和重试逻辑
                raise e