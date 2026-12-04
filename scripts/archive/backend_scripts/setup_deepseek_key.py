"""将 DeepSeek API key 写入 DB 配置。运行一次即可。"""
import sys, os
_backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_src_dir = os.path.join(_backend_dir, 'src')
sys.path.insert(0, _src_dir)

from src.core.extensions import db
from src.models.config_model import LLMConfig
from flask import Flask
from src.core.config import Config

DEEPSEEK_KEY = os.environ.get('DEEPSEEK_KEY', '').strip()
if not DEEPSEEK_KEY:
    print('ERROR: set DEEPSEEK_KEY environment variable first')
    sys.exit(1)

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)

with app.app_context():
    ds = db.session.get(LLMConfig, 3)
    if not ds:
        print('ERROR: LLMConfig id=3 not found')
        sys.exit(1)
    ds.base_url = 'https://api.deepseek.com'
    ds.model_name = 'deepseek-chat'
    ds.provider = 'custom'
    ds.api_key = DEEPSEEK_KEY
    ds.is_active = True
    db.session.commit()
    print('OK: DeepSeek config updated (id=3, deepseek-chat @ api.deepseek.com)')
