from datetime import datetime, timezone
import uuid
import json
import os

from src.core.extensions import db
from src.models.task_log import TaskLog
from src.models.cloud_engine_config_model import CloudEngineConfig
from src.infrastructure.adapters.engine import AdapterFactory
from src.infrastructure.adapters.engine.payload_utils import decode_base64, decode_base64_list
from src.application.task.task_executor_service import TaskExecutor
from src.services.media.image_service import ImageService
from src.utils.logger import global_logger, get_task_logger
from src.utils.task_state_machine import TaskStateMachine


class CloudRunner:
    """统一云端引擎执行器

    根据 CloudEngineConfig.provider 字段将任务路由到具体的云端 Provider：
    - gpt_image: VectorEngine / OpenAI gpt-image-2
    - flux: Replicate Flux
    - gemini: Google Gemini（待实现）
    """

    @staticmethod
    def execute(task_id: str, app):
        task_log = get_task_logger(task_id=task_id)
        with app.app_context():
            task = db.session.get(TaskLog, task_id)
            if not task:
                raise ValueError(f"任务不存在: {task_id}")

            if TaskStateMachine.is_task_cancelled(task_id):
                task_log.info("任务已被取消，跳过执行")
                return

            if not TaskStateMachine.transition_to_running(task_id):
                raise RuntimeError(f"任务 #{task_id} 状态转换失败，可能已被其他线程处理")

            try:
                params = json.loads(task.params) if isinstance(task.params, str) else task.params
                cloud_params = params.get('params', params)
                requested_provider = cloud_params.get('provider')

                config = None
                if requested_provider:
                    config = CloudEngineConfig.query.filter_by(
                        is_active=True, provider=requested_provider
                    ).first()
                    if not config:
                        raise Exception(f"未配置或未激活云端 Provider: {requested_provider}")
                if not config:
                    config = CloudEngineConfig.query.filter_by(is_active=True).first()
                if not config:
                    raise Exception("未配置或未激活云端引擎，请先在设置中配置。")
                provider_name = requested_provider or config.provider or 'gpt_image'

                requested_model = cloud_params.get('model')
                if not isinstance(requested_model, str) or not requested_model.strip():
                    if requested_model is not None:
                        task_log.warning(
                            f"⚠️ 收到非字符串 model 字段 (type={type(requested_model).__name__})，"
                            f"回退到配置默认模型 {config.model_name}"
                        )
                    requested_model = config.model_name

                # payload 只装 raw user values + 工程字段（_images/_mask/_provider/_config）
                # 各 Provider 自己决定用哪些字段、补哪些默认、走哪个 endpoint
                payload: dict = dict(cloud_params)
                payload['model'] = requested_model
                if not payload.get('prompt'):
                    payload['prompt'] = task.prompt or ''

                image_bytes_list = []
                mask_bytes = None

                if task.uploaded_image_path and os.path.exists(task.uploaded_image_path):
                    with open(task.uploaded_image_path, 'rb') as f:
                        image_bytes_list.append(f.read())
                    task_log.info(f"📷 从临时目录读取图片: {task.uploaded_image_path}")

                # 参考图：优先从文件路径读取（新格式），兼容旧 base64 格式
                ref_paths = cloud_params.get('_extra_image_paths', [])
                if ref_paths:
                    for rp in ref_paths:
                        if isinstance(rp, str) and os.path.exists(rp):
                            with open(rp, 'rb') as f:
                                image_bytes_list.append(f.read())
                            task_log.info(f"📷 从临时文件读取参考图: {rp}")
                else:
                    reference_images = cloud_params.get('reference_images') or cloud_params.get('_extra_images', [])
                    # 面板上传值为 [{data, name}]，取 data 后再解码
                    normalized_refs = [
                        (r.get('data') if isinstance(r, dict) else r)
                        for r in reference_images
                    ]
                    image_bytes_list.extend(decode_base64_list(normalized_refs))

                # 蒙版：优先从文件路径读取，兼容旧 base64 格式
                mask_path = cloud_params.get('_mask_path')
                if mask_path and os.path.exists(mask_path):
                    with open(mask_path, 'rb') as f:
                        mask_bytes = f.read()
                else:
                    mask_b64 = cloud_params.get('mask_image') or cloud_params.get('mask')
                    mask_bytes = decode_base64(mask_b64)

                if image_bytes_list:
                    payload['_images'] = image_bytes_list

                if mask_bytes:
                    payload['_mask'] = mask_bytes

                payload['_provider'] = provider_name
                payload['_config'] = config

                adapter = AdapterFactory.get_adapter('cloud')
                client_id = str(uuid.uuid4())
                target_url = config.base_url.rstrip('/')

                get_all = int(cloud_params.get('n', 1)) > 1
                result_data = TaskExecutor.execute_on_engine(
                    adapter, payload, target_url, client_id, task_id,
                    timeout=600, get_all_images=get_all
                )

                # 执行后检查任务是否已被取消（防止保存已取消任务的结果）
                if TaskStateMachine.is_task_cancelled(task_id):
                    task_log.info("任务已被取消，跳过结果保存")
                    return

                if isinstance(result_data, list):
                    local_urls = [ImageService.save_image_bytes(b, prefix="cloud", subdirectory="cloud") for b in result_data]
                    task.image_url = local_urls[0]
                    task.output_data = json.dumps({"type": "image", "images": local_urls})
                else:
                    local_url = ImageService.save_image_bytes(result_data, prefix="cloud", subdirectory="cloud")
                    task.image_url = local_url
                    task.output_data = json.dumps({"type": "image", "images": [local_url]})

                snapshot = {
                    "engine": "cloud",
                    "provider": provider_name,
                    "model": requested_model,
                    "mode": 'edits' if image_bytes_list else 'generations',
                }
                ref_names = cloud_params.get('reference_image_names')
                if isinstance(ref_names, list) and any(isinstance(n, str) and n for n in ref_names):
                    snapshot['reference_image_names'] = ref_names

                task_log.info(f"✅ 云端任务完成")
                TaskStateMachine.transition_to_completed(
                    task_id,
                    image_url=task.image_url,
                    output_data=task.output_data,
                    execution_snapshot=json.dumps(snapshot, ensure_ascii=False),
                )
                task_log.info(f"✅ 云端任务完成 (耗时: {task.execution_time_ms}ms)")

                if task.uploaded_image_path and os.path.exists(task.uploaded_image_path):
                    try:
                        os.remove(task.uploaded_image_path)
                    except Exception as e:
                        task_log.warning(f"清理临时图片失败: {task.uploaded_image_path}, 错误: {e}")

                # 清理参考图/蒙版临时文件
                for rp in (cloud_params.get('_extra_image_paths') or []):
                    if isinstance(rp, str) and os.path.exists(rp):
                        try:
                            os.remove(rp)
                        except Exception:
                            pass
                mp = cloud_params.get('_mask_path')
                if mp and os.path.exists(mp):
                    try:
                        os.remove(mp)
                    except Exception:
                        pass

            except Exception as e:
                db.session.rollback()
                task_log.error(f"❌ 云端任务失败: {e}", exc_info=True)
                import traceback as _tb
                TaskStateMachine.transition_to_failed(
                    task_id,
                    error_message=str(e),
                    error_traceback=_tb.format_exc(),
                )
                # 清理参考图/蒙版临时文件
                try:
                    cp = cloud_params if 'cloud_params' in locals() else {}
                    for rp in (cp.get('_extra_image_paths') or []):
                        if isinstance(rp, str) and os.path.exists(rp):
                            os.remove(rp)
                    mp = cp.get('_mask_path')
                    if mp and os.path.exists(mp):
                        os.remove(mp)
                except Exception:
                    pass
                raise


# 向后兼容别名（过渡期保留）
CloudImageRunner = CloudRunner
