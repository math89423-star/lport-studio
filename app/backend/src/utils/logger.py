import logging
import logging.handlers
import os
import sys

# 进程退出/测试收尾时目标流可能已关闭；关掉标准库的错误回显，
# 避免 atexit 阶段的收尾日志把测试 summary 冲掉。
logging.raiseExceptions = False

# 确保日志目录存在
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "logs")
if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)


def _ensure_utf8_stream(stream):
    """Windows 下 stdout/stderr 默认是 cp936，emoji 会触发 UnicodeEncodeError。
    这里尽量把底层编码切到 utf-8；失败则不动，由 handler 的 errors='replace' 兜底。
    """
    if sys.platform != 'win32':
        return stream
    try:
        reconfigure = getattr(stream, 'reconfigure', None)
        if callable(reconfigure):
            reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    return stream


class SafeStreamHandler(logging.StreamHandler):
    """写入时若遇到目标编码无法表示的字符，用 '?' 兜底，不再向上抛 UnicodeEncodeError。

    ASCII-only 场景完全等价于原 StreamHandler；出现 emoji 或生僻字时，
    先尝试直接写，失败则按目标流的编码以 'replace' 策略重新序列化。
    """

    def emit(self, record):
        try:
            super().emit(record)
        except UnicodeEncodeError:
            try:
                msg = self.format(record)
                stream = self.stream
                encoding = getattr(stream, 'encoding', None) or 'utf-8'
                stream.write(msg.encode(encoding, errors='replace').decode(encoding, errors='replace'))
                stream.write(self.terminator)
                self.flush()
            except Exception:
                self.handleError(record)
        except ValueError:
            # 目标流已关闭（进程退出阶段：atexit 里的看门狗/执行器仍在打日志，
            # 或测试收尾时 pytest 关掉捕获流）。丢弃这条即可 —— 不让收尾日志
            # 反过来刷一屏 "Logging error" 或盖掉测试 summary。
            pass

class ContextFilter(logging.Filter):
    """
    一个日志过滤器，允许在日志中动态注入 task_id 或 gpu_id 
    """
    def filter(self, record):
        if not hasattr(record, 'task_id'):
            record.task_id = 'SYSTEM'
        if not hasattr(record, 'gpu_id'):
            record.gpu_id = 'N/A'
        return True

def setup_logger(name="AiPlatform"):
    """
    初始化并配置全局日志引擎
    """
    logger = logging.getLogger(name)
    
    # 如果已经配置过，直接返回，防止重复打印
    if logger.handlers:
        return logger
        
    logger.setLevel(logging.DEBUG)
    logger.addFilter(ContextFilter())

    # 定义统一的日志格式 (包含时间、级别、模块、TaskID 和具体信息)
    formatter = logging.Formatter(
        fmt="[%(asctime)s] [%(levelname)s] [%(name)s] [Task:%(task_id)s] - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # 1. 控制台输出 (Stdout) - 用于开发调试
    console_handler = SafeStreamHandler(_ensure_utf8_stream(sys.stdout))
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 2. 常规日志文件 (按大小轮转：最大 10MB，保留 5 个备份)
    info_file = os.path.join(LOG_DIR, "app_info.log")
    file_handler = logging.handlers.RotatingFileHandler(
        info_file, maxBytes=10*1024*1024, backupCount=5, encoding='utf-8'
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # 3. 错误专线日志文件 (只记录 ERROR 及以上级别，方便快速定位宕机原因)
    error_file = os.path.join(LOG_DIR, "app_error.log")
    error_handler = logging.handlers.RotatingFileHandler(
        error_file, maxBytes=10*1024*1024, backupCount=5, encoding='utf-8'
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)
    logger.addHandler(error_handler)

    return logger

# 暴露出全局单例 logger
global_logger = setup_logger()

# 提供一个辅助方法，方便生成携带上下文的 logger adapter
def get_task_logger(task_id=None, gpu_id=None):
    extra = {}
    if task_id: extra['task_id'] = task_id
    if gpu_id: extra['gpu_id'] = gpu_id
    return logging.LoggerAdapter(global_logger, extra)