# backend/app/api/core/task_generation/submit.py
"""
通用任务提交路由
"""

import base64
import json
from typing import Tuple
from flask import request, jsonify, Response

from src.services.execution.task_service import TaskService
from src.services.cluster.comfy_service import ComfyService
from src.services.execution.task_history_service import TaskHistoryService
from src.utils.logger import global_logger


def submit_task() -> Tuple[Response, int]:
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    data = request.json if request.is_json else json.loads(request.form.get('params', '{}'))
    if not data:
        return jsonify({"message": "error", "error": "Empty payload"}), 400

    template_id = data.get('template_id')
    task_type = data.get('task_type', 'txt2img')

    if not template_id and data.get('engine_type') not in ('cloud', 'gpt_image'):
        if task_type not in ['txt2img', 'img2img', 'upscale', 'preprocess', 'custom_workflow', 'inpaint']:
            return jsonify({"message": "error", "error": "Invalid task_type"}), 400

    if task_type == 'custom_workflow' and not template_id:
        if not data.get('custom_workflow_data'):
            return jsonify({"message": "error", "error": "Missing custom_workflow_data for custom task"}), 400
    elif not template_id:
        if not data.get('prompt') and task_type not in ['upscale', 'preprocess']:
            return jsonify({"message": "error", "error": "Missing prompt"}), 400

    image_bytes = None
    filename = None

    if 'image' in request.files:
        file = request.files['image']
        image_bytes = file.read()
        filename = file.filename
    elif 'image' in data and data['image']:
        try:
            image_data = data['image']
            if "," in image_data:
                image_data = image_data.split(",")[1]
            image_bytes = base64.b64decode(image_data)
            filename = data.get('image_filename', 'uploaded_image.png')
        except Exception as e:
            return jsonify({"message": "error", "error": f"Invalid image data: {str(e)}"}), 400
    try:
        task = TaskService.create_generation_task(data, image_bytes, filename)

        source_intent_id = data.get('source_intent_id')
        if source_intent_id:
            try:
                from src.services.ai.copilot.intent_service import CopilotIntentService
                linked = CopilotIntentService.link_task_and_advance(task, source_intent_id)
                if linked:
                    global_logger.info(f"✅ [API] /submit 意图事务已写入: {source_intent_id}")
                else:
                    global_logger.warning(
                        f"⚠️ [API] /submit source_intent_id={source_intent_id} 未找到对应记录"
                    )
            except Exception as link_err:
                global_logger.warning(f"⚠️ [API] /submit intent 状态推进失败: {link_err}")
                CopilotIntentService.rollback()

        return jsonify({
            "message": "success",
            "data": {
                "task_id": task.id,
                "status": task.status
            }
        }), 201
    except Exception as e:
        global_logger.error(f"❌ 任务提交验证失败: {str(e)}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


def preprocess_image() -> Tuple[Response, int]:
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        if 'image' not in request.files:
            return jsonify({"error": "No image file provided"}), 400
        file = request.files['image']
        if file.filename == '':
            return jsonify({"error": "Empty file"}), 400
        types_str = request.form.get('types', 'canny')
        process_types = [t.strip() for t in types_str.split(',') if t.strip()]

        params_str = request.form.get('params', '{}')
        try:
            process_params = json.loads(params_str)
        except json.JSONDecodeError:
            return jsonify({"error": "Invalid JSON format in params"}), 400

        image_bytes = file.read()

        task_params = {
            "task_type": "preprocess",
            "preprocessors": process_types,
            "gpu_id": "auto"
        }
        for p_type in process_types:
            key = p_type.lower()
            if key in process_params:
                task_params[key] = process_params[key]

        task = TaskService.create_generation_task(task_params, image_bytes, file.filename)
        return jsonify({"message": "Preprocess task created successfully", "data": {"task_id": task.id, "status": task.status}}), 201
    except Exception as e:
        error_msg = f"预处理调度错误: {str(e)}"
        global_logger.error(f"🔥 {error_msg}", exc_info=True)
        return jsonify({"error": error_msg}), 500


def stop_task(task_id: str) -> Tuple[Response, int]:
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        clean_task_id = str(task_id).strip()
        task = TaskHistoryService.get_by_id(clean_task_id)

        if not task:
            return jsonify({"message": "warning", "error": "未找到指定任务"}), 404

        gpu_id = task.gpu_id  # 先保存，状态机提交后会 refresh session

        from src.utils.task_state_machine import TaskStateMachine
        TaskStateMachine.transition_to_cancelled(clean_task_id, "User Interrupted (用户手动中止)")

        interrupt_success = False
        if gpu_id and gpu_id != -1:
            gpu = TaskHistoryService.get_gpu_by_id(gpu_id)
            if gpu:
                global_logger.info(f"🎯 [Task:{clean_task_id}] 命中目标 GPU，准备狙击算力: {gpu.name}")
                interrupt_success = ComfyService.interrupt_task(gpu.url)

        if not interrupt_success:
            global_logger.warning(f"⚠️ [Task:{clean_task_id}] 精确中断未生效，"
                                f"尝试重试目标GPU中断 (不做全集群广播以避免误杀其他任务)")
            if gpu_id and gpu_id != -1:
                gpu = TaskHistoryService.get_gpu_by_id(gpu_id)
                if gpu:
                    ComfyService.interrupt_task(gpu.url)
        return jsonify({"message": "success", "data": "任务已成功中断"}), 200

    except Exception as e:
        global_logger.error(f"❌ 中断任务路由发生内部错误: {str(e)}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500
