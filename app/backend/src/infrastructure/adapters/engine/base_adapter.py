# infrastructure/adapters/engine/base_adapter.py

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional

class BaseEngineAdapter(ABC):
    """
    引擎适配器基类

    定义了所有 AI 引擎适配器必须实现的接口规范。
    任何想要接入系统的 AI 引擎（ComfyUI, SD WebUI, 云图引擎等）
    都必须实现此接口。

    设计原则：
    - 依赖倒置：业务代码依赖抽象接口，不依赖具体实现
    - 可扩展性：新增引擎只需实现接口
    - 可测试性：可以 mock 适配器进行测试
    """

    @abstractmethod
    def ping(self, url: str) -> Dict[str, Any]:
        """
        探测节点健康状态及硬件占用

        Args:
            url: 引擎节点 URL

        Returns:
            Dict 包含以下字段：
            - status: "online" | "busy" | "offline"
            - queue_depth: int - 队列深度
            - vram_total_mb: int - 显存总量（MB）
            - vram_free_mb: int - 显存可用量（MB）
            - gpu_name: str - GPU 名称（可选）
            - temperature: int - GPU 温度（可选）
        """
        pass

    @abstractmethod
    def scan_assets(self, url: str) -> Dict[str, list]:
        """
        扫描远程节点资产列表

        Args:
            url: 引擎节点 URL

        Returns:
            Dict 包含资产列表：
            {
                "checkpoints": [...],
                "loras": [...],
                "controlnets": [...],
                "upscale_models": [...],
                "custom_nodes": [...]
            }
        """
        pass

    @abstractmethod
    def submit_task(self, payload: Dict[str, Any], url: str, client_id: Optional[str] = None) -> str:
        """
        提交任务到引擎

        Args:
            payload: 任务载荷（工作流 JSON）
            url: 引擎节点 URL
            client_id: 客户端 ID（用于 WebSocket 进度监听）

        Returns:
            str: 引擎返回的任务 ID（如 ComfyUI 的 prompt_id）

        Raises:
            ConnectionError: 连接失败
            ValueError: 参数错误
        """
        pass

    @abstractmethod
    def fetch_result(self, task_id: str, url: str, timeout: int = 300, get_all: bool = False) -> Any:
        """
        获取任务执行结果（阻塞/轮询）

        Args:
            task_id: 任务 ID
            url: 引擎节点 URL
            timeout: 超时时间（秒）
            get_all: 是否获取所有输出（多图场景）

        Returns:
            - 图像引擎：bytes 或 List[bytes]
            - 文本引擎：Dict 或 str

        Raises:
            TimeoutError: 执行超时
            RuntimeError: 执行失败
        """
        pass

    @abstractmethod
    def interrupt(self, url: str) -> bool:
        """
        中断当前任务执行

        Args:
            url: 引擎节点 URL

        Returns:
            bool: 是否成功中断
        """
        pass

    @abstractmethod
    def listen_progress(self, url: str, client_id: str, task_id: str, progress_dict: dict, stop_event):
        """
        监听任务执行进度（WebSocket）

        Args:
            url: 引擎节点 URL
            client_id: 客户端 ID
            task_id: 任务 ID
            progress_dict: 进度字典（共享状态）
            stop_event: 停止事件

        Note:
            此方法在后台线程中运行，通过 progress_dict 更新进度
            如果引擎不支持进度监听，可以留空实现
        """
        pass

    @abstractmethod
    def upload_asset(self, asset_bytes: bytes, filename: str, url: str) -> dict:
        """
        上传资产到引擎节点

        Args:
            asset_bytes: 资产二进制数据
            filename: 文件名
            url: 引擎节点 URL

        Returns:
            Dict 包含上传结果：
            {
                "name": str,  # 引擎中的文件名
                "subfolder": str,  # 子目录（可选）
                "type": str  # 文件类型（可选）
            }

        Raises:
            ConnectionError: 上传失败
        """
        pass
