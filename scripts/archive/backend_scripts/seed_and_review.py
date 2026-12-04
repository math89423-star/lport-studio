"""
种子测试 run + 真实 DeepSeek 静态审查端到端测试。

用法: set DEEPSEEK_KEY=sk-xxx && cd app/backend && python scripts/seed_and_review.py
"""
import sys, io, os, json, uuid
from datetime import datetime, timezone

# path setup
_backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_src_dir = os.path.join(_backend_dir, 'src')
if _src_dir not in sys.path:
    sys.path.insert(0, _src_dir)

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from src.core.extensions import db
from src.models.config_model import LLMConfig
from src.models.execution_models import WorkflowRun, NodeRun, WorkflowRunStatus, NodeRunStatus
from src.models.static_review import StaticReviewSession, ReviewProposalRecord, ReviewLintFailure
from src.services.inspection_context_pack_builder import InspectionContextPackBuilder
from src.services.static_review_service import StaticReviewService
from src.services.static_review_application_service import StaticReviewApplicationService
from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
from src.infrastructure.persistence.repositories.execution_repository import ExecutionRepository
from src.services import param_schema_service as pss
from src.services.cluster import asset_service as asset_svc
from src.services.cluster import gpu_config_service as gpu_svc

from flask import Flask
from src.core.config import Config

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)

DEEPSEEK_KEY = os.environ.get('DEEPSEEK_KEY', '')

with app.app_context():
    # ── Step 1: 修正 DeepSeek 配置 ──
    print('=== Step 1: 配置 DeepSeek ===')
    ds_config = db.session.get(LLMConfig, 3)
    if ds_config:
        ds_config.base_url = 'https://api.deepseek.com'
        ds_config.provider = 'custom'
        ds_config.model_name = 'deepseek-chat'
        if DEEPSEEK_KEY:
            ds_config.api_key = DEEPSEEK_KEY
        ds_config.is_active = True
        db.session.commit()
        print(f'  OK: DeepSeek config updated (id=3, model={ds_config.model_name}, base_url={ds_config.base_url})')
    else:
        print('  No config id=3 found!')
        sys.exit(1)

    # ── Step 2: 种子一个含故意错误参数的工作流 run ──
    print('\n=== Step 2: 创建测试 run ===')
    run_id = f'test-review-{uuid.uuid4().hex[:8]}'

    # 模拟 Anima 管线的 nodes: intent_blueprint → param_schema:anima_base → text_output
    # 故意制造问题: steps=150 (超限), cfg=30 (偏高), 缺少 scene 词
    nodes_json = [
        {
            "id": "node_intent",
            "type": "intent_blueprint",
            "data": {
                "params": {
                    "user_intent": "雷电将军在海边，傍晚，wlop风格",
                    "scene": "beach, sunset",
                    "characters": ["raiden shogun"],
                    "style": "wlop",
                    "lighting": "golden hour",
                    "composition": "medium shot",
                    "negative_constraints": ""
                }
            }
        },
        {
            "id": "node_params",
            "type": "param_schema:anima_base",
            "data": {
                "params": {
                    "prompt": "masterpiece, best quality, 1girl, raiden shogun",
                    "negative_prompt": "lowres, bad anatomy, ugly",
                    "width": 1024,
                    "height": 1024,
                    "steps": 150,
                    "cfg": 30.0,
                    "sampler": "euler",
                    "scheduler": "normal",
                    "seed": -1
                }
            }
        },
        {
            "id": "node_output",
            "type": "text_output",
            "data": {
                "params": {
                    "positive_prompt": "masterpiece, best quality, 1girl, raiden shogun",
                    "negative_prompt": "lowres, bad anatomy, ugly",
                    "width": 1024,
                    "height": 1024,
                    "steps": 150,
                    "cfg": 30.0
                }
            }
        }
    ]
    edges_json = [
        {"from": "node_intent", "to": "node_params", "sourceHandle": "output", "targetHandle": "prompt"},
        {"from": "node_params", "to": "node_output", "sourceHandle": "output", "targetHandle": "input"}
    ]

    wf_run = WorkflowRun(
        id=run_id,
        status=WorkflowRunStatus.COMPLETED.value,
        nodes_json=json.dumps(nodes_json, ensure_ascii=False),
        edges_json=json.dumps(edges_json, ensure_ascii=False),
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        revision=0,
    )
    db.session.add(wf_run)

    # Seed node_runs with outputs
    node_runs_data = [
        {
            "node_id": "node_intent",
            "node_type": "intent_blueprint",
            "output": {"user_intent": "雷电将军在海边，傍晚，wlop风格", "scene": "beach, sunset", "characters": ["raiden shogun"], "style": "wlop", "lighting": "golden hour", "negative_constraints": ""},
        },
        {
            "node_id": "node_params",
            "node_type": "param_schema:anima_base",
            "output": {"status": "ok"},
        },
        {
            "node_id": "node_output",
            "node_type": "text_output",
            "output": {
                "positive_prompt": "masterpiece, best quality, 1girl, raiden shogun",
                "negative_prompt": "lowres, bad anatomy, ugly",
                "width": 1024, "height": 1024, "steps": 150, "cfg": 30.0,
                "sampler": "euler", "scheduler": "normal", "seed": -1,
            },
        },
    ]
    for nr_data in node_runs_data:
        nr = NodeRun(
            id=f'nr-{uuid.uuid4().hex[:8]}',
            workflow_run_id=run_id,
            node_id=nr_data["node_id"],
            node_type=nr_data["node_type"],
            status=NodeRunStatus.COMPLETED.value,
            output_snapshot=json.dumps(nr_data["output"], ensure_ascii=False),
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
        )
        db.session.add(nr)

    db.session.commit()
    print(f'  OK: test run created: {run_id}')

    # ── Step 3: 构建 ContextPack (0 LLM) ──
    print('\n=== Step 3: 构建 ContextPack ===')
    exec_repo = ExecutionRepository()
    pack_builder = InspectionContextPackBuilder(
        execution_repo=exec_repo,
        param_schema_service=pss.ParamSchemaService,
        asset_service=asset_svc.AssetService,
        gpu_config_service=gpu_svc.GPUConfigService,
    )
    pack = pack_builder.build(run_id, pack_mode="standard")
    print(f'  pack_hash: {pack.pack_hash}')
    print(f'  evidence_count: {len(pack.evidence_index)}')
    print(f'  target_index_keys: {len(pack.target_index)}')
    # 显示 param_sheet 中的关键参数
    for fact in pack.param_sheet:
        f = fact.fact
        print(f'    {fact.target_path}: value={f.get("value")} (min={f.get("min")}, max={f.get("max")})')

    # ── Step 4: 调用 DeepSeek LLM 审查 ──
    print('\n=== Step 4: 调用 DeepSeek LLM 审查 ===')
    review_svc = StaticReviewService(pack_builder=pack_builder)

    try:
        result = review_svc.create_review(
            run_id=run_id,
            reviewer_llm_config_id='3',  # DeepSeek config id
            pack_mode='standard',
        )
        print(f'  session_id: {result.session_id}')
        print(f'  status: {result.status}')
        print(f'  findings: {len(result.findings)}')
        for f in result.findings:
            print(f'    [{f.get("severity")}] [{f.get("dimension")}] {f.get("claim")[:120]}')
        print(f'  proposals: {len(result.proposals)}')
        for p in result.proposals:
            print(f'    proposal {p.get("proposal_id")}:')
            for op in p.get("ops", []):
                print(f'      {op.get("target")}: {op.get("old_value")} -> {op.get("new_value")}')
            print(f'      rationale: {p.get("rationale", "")[:120]}')
        print(f'  lint_failures: {len(result.lint_failures)}')
        for lf in result.lint_failures:
            print(f'    {lf.get("code")}: {lf.get("message", "")[:120]}')
    except Exception as e:
        print(f'  ERROR: {e}')
        import traceback
        traceback.print_exc()

    print('\n=== Done ===')
