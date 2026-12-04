#!/usr/bin/env bash
# L-Port 后端快速回归：只跑与队列 / 任务实体 / 工作流转换 / 插件契约 / API system 相关的核心用例。
# 这些用例不依赖外部 LLM、ComfyUI、GPU 或正在运行的后端，适合提交前自检。
#
# 用法：
#   bash scripts/test-core.sh
#   PYTHON=/path/to/python bash scripts/test-core.sh
#
# 完整套件（含依赖运行中容器 / 外部 provider 的集成用例）：
#   cd app/backend && PYTHONPATH=. python -m pytest tests/ -q

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/app/backend"

PYTHON="${PYTHON:-python}"
export PYTHONPATH=.

"$PYTHON" -m pytest \
  tests/test_persistent_task_queue.py \
  tests/test_execution_broker_quote.py \
  tests/test_task_entity.py \
  tests/test_task_repository.py \
  tests/test_workflow_convert_no_execute.py \
  tests/test_plugin_manifest.py \
  tests/test_api_system.py \
  -q
