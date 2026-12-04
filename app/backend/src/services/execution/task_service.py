# backend/app/services/execution/task_service.py
import json
import os
import uuid
from datetime import datetime

from src.models.task_log import TaskLog
from src.utils.logger import get_task_logger
from src.core.extensions import db
from src.core import extensions as _ext
from src.core.config import Config

from flask import current_app

# 共享内存进度字典 (供 API 读取，由 TaskDispatcher 更新)
# ⚠️ 已迁移到 TaskDispatcher.TASK_PROGRESS，此处保留为兼容性别名
from src.services.execution.task_dispatcher import TaskDispatcher
TASK_PROGRESS = TaskDispatcher.TASK_PROGRESS

class TaskService:
    @staticmethod
    def create_generation_task(task_params, image_bytes=None, filename=None, display_name=None):
        template_id = task_params.get('template_id')
        user_display_name = display_name or task_params.get('display_name') or None

        # 🔧 处理图片上传：保存到临时目录
        uploaded_image_path = None
        if image_bytes and filename:
            # 确保临时目录存在
            temp_dir = Config.TEMP_DIR
            os.makedirs(temp_dir, exist_ok=True)

            # 生成唯一文件名
            file_ext = os.path.splitext(filename)[1] or '.png'
            unique_filename = f"{uuid.uuid4()}{file_ext}"
            uploaded_image_path = os.path.join(temp_dir, unique_filename)

            # 保存图片到临时目录
            with open(uploaded_image_path, 'wb') as f:
                f.write(image_bytes)

            get_task_logger().info(f"📷 图片已保存到临时目录: {uploaded_image_path}")

        # ==========================================
        # ☁️ 云端图像引擎模式
        # ==========================================
        if task_params.get('engine_type') in ('cloud', 'gpt_image'):
            prompt = task_params.get('prompt', '')
            template_id = task_params.get('template_id')

            # 查找模版名称
            template_name = None
            if template_id:
                from src.models.workflow_template import WorkflowTemplate
                tpl = db.session.get(WorkflowTemplate, template_id)
                if tpl:
                    template_name = tpl.name

            # 参数单：只存用户参数，剔除大体积 base64 图片数据（文件路径保留，体积小）
            _LARGE_FIELDS = {'_extra_images', '_images', 'mask', 'mask_image', 'reference_images'}
            cloud_params = {k: v for k, v in task_params.items()
                            if k not in ('template_id', 'gpu_id', 'priority') and k not in _LARGE_FIELDS}
            if template_id:
                cloud_params['template_id'] = template_id
            if template_name:
                cloud_params['template_name'] = template_name

            task = TaskLog(
                task_type='cloud',
                engine_type='cloud',
                original_prompt=f"[{template_name or 'cloud'}] {prompt[:30]}..." if prompt else f"[{template_name or 'cloud'}] 云端图像生成",
                prompt=prompt,
                params=json.dumps(cloud_params, ensure_ascii=False),
                workflow_data='{}',
                status='pending',
                gpu_id=-1,
                uploaded_image_path=uploaded_image_path,
                display_name=user_display_name
            )
            db.session.add(task)
            db.session.commit()

            _ext.task_queue.submit(
                task.id,
                priority=int(task_params.get('priority', 5))
            )

            depth = _ext.task_queue.get_queue_depth()
            get_task_logger(task_id=task.id).info(
                f"📥 [云端任务] 已进入调度队列 | "
                f"队列状态: [运行:{depth['running']}] [排队:{depth['queued']}]"
            )
            return task

        # ==========================================
        # 🟢 现代模式：盲投编译 (TemplateEngine)
        # ==========================================
        if template_id:
            from src.models.workflow_template import WorkflowTemplate
            from src.models.workflow_preset import WorkflowPreset

            template = db.session.get(WorkflowTemplate, template_id)
            if not template: raise ValueError(f"模板不存在: {template_id}")

            user_params = task_params.get('params', {})
            preset_id = task_params.get('preset_id')

            gpu_id = -1 if str(task_params.get('gpu_id')).lower() == 'auto' else task_params.get('gpu_id')
            prompt = user_params.get('prompt', '')
            display_prompt = f"[{template.name}] {prompt[:30]}..." if prompt else f"[{template.name}] 模板渲染任务"

            # 🔧 参数单：存储用户视角的参数（user_params），而非 ComfyUI 内部 wrapper
            # 🔧 BUG-FIX: 保持嵌套结构 {template_id, template_name, params: {...}}
            # TaskScheduler 读取时用 params.get('params', {}) 提取用户参数
            param_sheet = {
                'template_id': template_id,
                'template_name': template.name,
                'params': dict(user_params),
                'gpu_id': gpu_id,
            }
            if task_params.get('a2a_job_id'):
                param_sheet['a2a_job_id'] = str(task_params['a2a_job_id'])

            task = TaskLog(
                task_type=template.category,
                engine_type=template.target_engine,
                original_prompt=display_prompt, prompt=prompt, negative_prompt=user_params.get('negative_prompt', ''),
                params=json.dumps(param_sheet, ensure_ascii=False),
                workflow_data='',  # 工作流将在调度时生成
                status='pending', gpu_id=gpu_id,
                uploaded_image_path=uploaded_image_path,  # 🔧 保存图片路径
                preset_id=preset_id,  # 🔧 关联参数单
                display_name=user_display_name
            )
            db.session.add(task)
            template.total_uses += 1

            # 🔧 参数单使用统计
            if preset_id:
                preset = db.session.get(WorkflowPreset, preset_id)
                if preset:
                    preset.usage_count += 1

            db.session.commit()

            # 提交到调度器（只提交 task_id，不执行任何逻辑）
            _ext.task_queue.submit(
                task.id,
                priority=int(task_params.get('priority', 5))
            )

            depth = _ext.task_queue.get_queue_depth()
            get_task_logger(task_id=task.id).info(
                f"📥 [模板任务] 已进入调度队列 | "
                f"队列状态: [运行:{depth['running']}] [排队:{depth['queued']}]"
            )
            return task

        # ==========================================
        # 🟠 遗留模式：向后兼容旧系统
        # ==========================================
        else:
            task_type = task_params.get('task_type', 'txt2img')
            gpu_id = -1 if str(task_params.get('gpu_id')).lower() == 'auto' else task_params.get('gpu_id')
            task_params['gpu_id'] = gpu_id
            prompt = task_params.get('prompt', '')

            # 🔧 参数单：剥离 ComfyUI 内部 workflow，只存用户参数
            param_sheet = {k: v for k, v in task_params.items() if k != 'custom_workflow_data'}
            workflow_json_str = json.dumps(task_params.get('custom_workflow_data', {}), ensure_ascii=False)

            task = TaskLog(
                task_type=task_type, engine_type='comfyui',
                original_prompt=f"[{task_type.upper()}] {prompt[:30]}..." if prompt else f"[{task_type.upper()}] Advanced Custom Graph",
                prompt=prompt, negative_prompt=task_params.get('negative_prompt', ''),
                params=json.dumps(param_sheet, ensure_ascii=False),
                workflow_data=workflow_json_str,
                status='pending', gpu_id=gpu_id,
                uploaded_image_path=uploaded_image_path,  # 🔧 保存图片路径
                display_name=user_display_name
            )
            db.session.add(task)
            db.session.commit()

            # 提交到调度器
            _ext.task_queue.submit(
                task.id,
                priority=int(task_params.get('priority', 5))
            )

            depth = _ext.task_queue.get_queue_depth()
            get_task_logger(task_id=task.id).info(
                f"📥 [遗留任务] 已进入调度队列 | "
                f"队列状态: [运行:{depth['running']}] [排队:{depth['queued']}]"
            )
            return task