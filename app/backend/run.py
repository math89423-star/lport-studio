# backend/run.py
# 功能描述：
# 后端启动主入口

import os
import sys

# Windows 默认 stdout/stderr 编码是 cp936(gbk)，emoji 会触发 UnicodeEncodeError。
# 这里统一切到 utf-8，让 print / logging.StreamHandler 都能正常写 emoji。
# 必须放在任何 import 之前，避免 logger 初始化时已捕获旧的 stdout 引用。
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

from dotenv import load_dotenv

base_dir = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(base_dir, '.env'))

# 添加 src 目录到 Python 路径
src_path = os.path.join(base_dir, 'src')
if src_path not in sys.path:
    sys.path.insert(0, src_path)

from src import create_app

app = create_app()

# 单机模式：无 worker 入口（串行执行器随 Flask 主进程）。

if __name__ == '__main__':
    port = int(os.environ.get('BACKEND_PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True, use_reloader=False)