# application/task/task_execution_context.py
"""
任务执行上下文 - 封装任务执行所需的所有参数

设计原则:
1. 不可变数据类 (frozen=True)
2. 明确的类型注解
3. 职责单一: 只做数据传递,不包含业务逻辑
"""

from dataclasses import dataclass
from typing import Optional, Dict, Any
from flask import Flask


@dataclass(frozen=True)
class TaskExecutionContext:
    """
    任务执行上下文

    封装了 CompiledTaskRunner 执行任务所需的所有参数,
    避免长参数列表,提高代码可读性和可维护性。

    Attributes:
        task_id: 任务 ID
        workflow: 已生成的工作流 JSON (API 格式)
        template_id: 模板 ID (可选,用于统计)
        image_bytes: 上传的图片字节流 (可选)
        filename: 图片文件名 (可选)
        target_server: 目标 ComfyUI 节点 URL
        app: Flask app 实例 (用于数据库访问)
        progress_dict: 进度字典 (共享状态,供 SSE 读取)
    """

    task_id: str
    workflow: Dict[str, Any]
    target_server: str
    app: Flask
    progress_dict: Dict[str, Any]

    # 可选字段
    template_id: Optional[str] = None
    image_bytes: Optional[bytes] = None
    filename: Optional[str] = None

    def __post_init__(self):
        """数据验证"""
        if not self.task_id:
            raise ValueError("task_id 不能为空")
        if not self.workflow:
            raise ValueError("workflow 不能为空")
        if not self.target_server:
            raise ValueError("target_server 不能为空")
        if not self.app:
            raise ValueError("app 不能为空")
        if self.progress_dict is None:
            raise ValueError("progress_dict 不能为 None")
