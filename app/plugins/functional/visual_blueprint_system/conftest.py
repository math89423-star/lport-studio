"""共享 pytest fixture 和路径设置 — Visual Blueprint System。

将 app/backend 和 app/plugins 加入 sys.path，使得测试能导入
plugin 模块（依赖 src.infrastructure.http.client 等后端模块）。
"""
import sys
from pathlib import Path

_vbs_root = Path(__file__).parent
# _vbs_root = .../app/plugins/functional/visual_blueprint_system
# parent^1 = .../app/plugins/functional
# parent^2 = .../app/plugins
# parent^3 = .../app
# parent^4 = .../  (project root)
_functional_root = _vbs_root.parent                 # app/plugins/functional
_plugins_root = _vbs_root.parent.parent             # app/plugins
_backend_root = _vbs_root.parent.parent.parent / "backend"  # app/backend
_project_root = _vbs_root.parent.parent.parent.parent        # project root

for p in (str(_project_root), str(_plugins_root), str(_functional_root), str(_backend_root)):
    if p not in sys.path:
        sys.path.insert(0, p)
