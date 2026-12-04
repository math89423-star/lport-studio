# backend/app/services/execution/task_dispatcher.py
"""
任务分发器 - 负责执行遗留模式任务

注意: 模板模式任务已由 TaskScheduler 直接调用 CompiledTaskRunner 处理。
此模块仅保留遗留任务(txt2img/img2img/inpaint/upscale/preprocess)的执行逻辑。

与 TaskScheduler 的分工：
- TaskScheduler: 负责队列管理、节点选择、调度策略、模板任务执行
- TaskDispatcher: 负责遗留任务的执行逻辑
"""

import json
import os
import time
import threading
from datetime import datetime, timezone

from src.core.extensions import db
from src.models.task_log import TaskLog
from src.utils.logger import global_logger, get_task_logger
from src.utils.task_state_machine import TaskStateMachine


class TaskDispatcher:
    """
    任务分发器 - 将调度器选中的任务下发到 ComfyUI 执行
    """

    # 共享进度字典（供 SSE 接口读取）
    TASK_PROGRESS = {}

    # 进度清理配置
    PROGRESS_CLEANUP_INTERVAL = 3600  # 清理间隔（秒）
    PROGRESS_MAX_AGE = 3600  # 进度数据最大保留时间（秒）

    # 清理线程引用
    _cleanup_thread = None
    _cleanup_stop_event = threading.Event()

    @staticmethod
    def start_progress_cleanup():
        """启动进度清理线程"""
        if TaskDispatcher._cleanup_thread is not None:
            global_logger.warning("⚠️ 进度清理线程已在运行")
            return

        TaskDispatcher._cleanup_stop_event.clear()
        TaskDispatcher._cleanup_thread = threading.Thread(
            target=TaskDispatcher._progress_cleanup_loop,
            daemon=True,
            name="ProgressCleanup"
        )
        TaskDispatcher._cleanup_thread.start()
        global_logger.info("🧹 进度清理线程已启动")

    @staticmethod
    def stop_progress_cleanup():
        """停止进度清理线程"""
        if TaskDispatcher._cleanup_thread is None:
            return

        TaskDispatcher._cleanup_stop_event.set()
        TaskDispatcher._cleanup_thread.join(timeout=5)
        TaskDispatcher._cleanup_thread = None
        global_logger.info("🛑 进度清理线程已停止")

    @staticmethod
    def _progress_cleanup_loop():
        """进度清理线程主循环"""
        global_logger.info("🧹 进度清理线程主循环已启动")

        while not TaskDispatcher._cleanup_stop_event.is_set():
            try:
                # 等待清理间隔
                time.sleep(TaskDispatcher.PROGRESS_CLEANUP_INTERVAL)

                # 清理过期进度数据
                cutoff_time = time.time() - TaskDispatcher.PROGRESS_MAX_AGE
                stale_keys = []

                for task_id, progress_data in TaskDispatcher.TASK_PROGRESS.items():
                    # 检查时间戳
                    if isinstance(progress_data, dict):
                        timestamp = progress_data.get('timestamp', 0)
                        if timestamp < cutoff_time:
                            stale_keys.append(task_id)

                # 删除过期数据
                for task_id in stale_keys:
                    del TaskDispatcher.TASK_PROGRESS[task_id]

                if stale_keys:
                    global_logger.info(f"🧹 清理了 {len(stale_keys)} 个过期进度记录")

            except Exception as e:
                global_logger.error(f"❌ 进度清理线程异常: {e}", exc_info=True)
                time.sleep(60)  # 出错后等待1分钟再重试

        global_logger.info("🛑 进度清理线程主循环已停止")

    @staticmethod
    def dispatch_and_execute(task_id: str, target_server: str):
        """
        分发并执行遗留模式任务

        注意: 模板模式任务已由 TaskScheduler 直接调用 CompiledTaskRunner 处理,
        此方法仅用于遗留的 txt2img/img2img/inpaint 等任务类型。

        Args:
            task_id: 任务 ID
            target_server: 目标 ComfyUI 节点 URL
        """
        task_log = get_task_logger(task_id=task_id)
        task = db.session.get(TaskLog, task_id)

        if not task:
            raise ValueError(f"任务不存在: {task_id}")

        # 状态迁移由具体 runner 负责（LegacyTaskRunner 内部会 transition_to_running）。
        # 这里不能先转一次，否则 runner 收到 running 任务会触发非法的 running→running。
        task_log.info(f"🚀 遗留任务开始执行 (节点: {target_server}, 类型: {task.task_type})")

        try:
            # 解析任务参数
            params = json.loads(task.params) if isinstance(task.params, str) else task.params

            # 执行遗留任务
            TaskDispatcher._execute_legacy_task(task, params, target_server)

            task_log.info(f"✅ 遗留任务执行成功")

        except Exception as e:
            task_log.error(f"❌ 遗留任务执行失败: {e}", exc_info=True)

            # 使用状态机进行原子化状态转换
            import traceback
            error_traceback = traceback.format_exc()
            TaskStateMachine.transition_to_failed(
                task_id,
                error_message=str(e),
                error_traceback=error_traceback
            )
            raise

        finally:
            # 清理进度信息
            TaskDispatcher.TASK_PROGRESS.pop(task_id, None)

    @staticmethod
    def _execute_legacy_task(task: TaskLog, params: dict, target_server: str):
        """
        执行遗留模式任务

        Args:
            task: 任务记录
            params: 任务参数
            target_server: 目标服务器
        """
        # 旧跑道已下线，转新跑道 (G3 deprecation 标记：仅加警告，不改行为，不删文件)
        # NOTE: CompiledTaskRunner.execute(ctx: TaskExecutionContext) 签名与旧跑道不一致，
        # 直接转调需构造 ctx，风险大，故此处只加 DeprecationWarning，不改逻辑。
        import warnings as _g3_warnings
        _g3_warnings.warn("_execute_legacy_task 已废弃，请转用 CompiledTaskRunner", DeprecationWarning, stacklevel=2)
        task_log = get_task_logger(task_id=task.id)
        task_log.warning("⚠️ _execute_legacy_task 已废弃 (旧跑道已下线，转新跑道)，当前仍走 LegacyTaskRunner 以保兼容")
        task_log.info(f"🔧 使用遗留模式执行任务 (类型: {task.task_type})")

        # 🔧 处理图片上传：从临时目录读取
        image_bytes = None
        filename = None

        if task.uploaded_image_path and os.path.exists(task.uploaded_image_path):
            # 从临时目录读取图片
            with open(task.uploaded_image_path, 'rb') as f:
                image_bytes = f.read()
            filename = os.path.basename(task.uploaded_image_path)
            task_log.info(f"📷 从临时目录读取图片: {task.uploaded_image_path}")

        # 调用原有的 LegacyTaskRunner 逻辑 (G3: try/except 包裹防 import 断裂，不改行为)
        try:
            from src.services.execution.runners.legacy_runner import LegacyTaskRunner
        except ImportError as _legacy_import_err:
            task_log.error(f"❌ LegacyTaskRunner 导入失败: {_legacy_import_err}")
            raise
        from flask import current_app

        app = current_app._get_current_object()

        try:
            # 调用 LegacyTaskRunner
            LegacyTaskRunner.execute(
                task_id=task.id,
                task_params=params,
                image_bytes=image_bytes,
                filename=filename,
                app=app,
                progress_dict=TaskDispatcher.TASK_PROGRESS
            )
        finally:
            # 🔧 清理临时图片
            if task.uploaded_image_path and os.path.exists(task.uploaded_image_path):
                try:
                    os.remove(task.uploaded_image_path)
                    task_log.info(f"🗑️ 已清理临时图片: {task.uploaded_image_path}")
                except Exception as e:
                    task_log.warning(f"⚠️ 清理临时图片失败: {e}")
