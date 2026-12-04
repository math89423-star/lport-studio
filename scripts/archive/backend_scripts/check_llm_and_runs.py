"""检查 LLM 配置和最近 workflow_runs — 为真实 LLM 端到端测试做准备。"""
import sys, io, os

# 确保 src/ 在 Python path 中（必须在 import src.* 之前）
_backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_src_dir = os.path.join(_backend_dir, 'src')
if _src_dir not in sys.path:
    sys.path.insert(0, _src_dir)

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from src.core.extensions import db
from src.models.config_model import LLMConfig
from src.models.execution_models import WorkflowRun
from flask import Flask
from src.core.config import Config

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)

with app.app_context():
    configs = LLMConfig.query.all()
    print('=== LLM Configs ===')
    for c in configs:
        provider = getattr(c, 'provider', '?') or '?'
        print(f'  id={c.id} name={c.config_name} provider={provider} model={c.model_name} base_url={c.base_url} active={c.is_active}')

    print()
    runs = WorkflowRun.query.order_by(WorkflowRun.created_at.desc()).limit(10).all()
    print('=== Recent WorkflowRuns ===')
    for r in runs:
        print(f'  id={r.id} status={r.status} created={r.created_at}')
