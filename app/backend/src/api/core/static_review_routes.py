"""Phase A 静态审查 API 路由

三个端点:
  POST   /api/reviews/static                      发起审查
  GET    /api/reviews/static/<session_id>         查询审查
  POST   /api/reviews/static/<session_id>/         决策 proposal
           proposals/<proposal_id>/decide

路由只做参数解析和响应包装，不直接查/改 DB，不调用 LLM。
"""

from flask import Blueprint, request

from src.api.api_response import ok, fail, not_found, bad_request
from src.schemas.static_review import (
    CreateStaticReviewRequest,
    DecideProposalRequest,
)
from src.utils.logger import global_logger

static_review_bp = Blueprint("static_review", __name__, url_prefix="/api/reviews/static")


# ── 懒加载 service（避免循环导入 + 支持 Flask app context） ──────

_service = None
_apply_service = None


def _get_service():
    """懒初始化 StaticReviewService（依赖 ExecutionRepository 等）。"""
    global _service
    if _service is None:
        from src.infrastructure.persistence.repositories.execution_repository import ExecutionRepository
        from src.services.inspection_context_pack_builder import InspectionContextPackBuilder
        from src.services import param_schema_service as pss
        from src.services.cluster import asset_service as asset_svc
        from src.services.cluster import gpu_config_service as gpu_svc
        from src.services.static_review_service import StaticReviewService

        exec_repo = ExecutionRepository()
        pack_builder = InspectionContextPackBuilder(
            execution_repo=exec_repo,
            param_schema_service=pss.ParamSchemaService,
            asset_service=asset_svc.AssetService,
            gpu_config_service=gpu_svc.GPUConfigService,
        )
        _service = StaticReviewService(pack_builder=pack_builder)
    return _service


def _get_apply_service():
    """懒初始化 StaticReviewApplicationService。"""
    global _apply_service
    if _apply_service is None:
        from src.infrastructure.persistence.repositories.execution_repository import ExecutionRepository
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        from src.services.static_review_application_service import StaticReviewApplicationService

        exec_repo = ExecutionRepository()
        edit_uc = EditCheckpointUseCase(exec_repo=exec_repo)
        _apply_service = StaticReviewApplicationService(
            edit_checkpoint_use_case=edit_uc,
            execution_repo=exec_repo,
        )
    return _apply_service


# ── Routes ────────────────────────────────────────────────────────

@static_review_bp.route("/", methods=["POST"])
def create_review():
    """发起静态审查。"""
    try:
        data = request.get_json(silent=True) or {}
        req = CreateStaticReviewRequest(**data)
    except Exception as e:
        return bad_request(f"Invalid request body: {e}")

    try:
        svc = _get_service()
        result = svc.create_review(
            run_id=req.run_id,
            reviewer_llm_config_id=req.reviewer_llm_config_id,
            pack_mode=req.pack_mode or "standard",
        )
        return ok(result.model_dump())
    except ValueError as e:
        return bad_request(str(e))
    except RuntimeError as e:
        return fail(str(e), 500)
    except Exception as e:
        global_logger.error(f"create_review 失败: {e}", exc_info=True)
        return fail(str(e))


@static_review_bp.route("/<session_id>", methods=["GET"])
def get_review(session_id):
    """查询静态审查结果。"""
    try:
        svc = _get_service()
        result = svc.get_review(session_id)
        if result is None:
            return not_found("Static review session not found")
        return ok(result.model_dump())
    except Exception as e:
        global_logger.error(f"get_review 失败: {e}", exc_info=True)
        return fail(str(e))


@static_review_bp.route("/<session_id>/proposals/<proposal_id>/decide", methods=["POST"])
def decide_proposal(session_id, proposal_id):
    """对单条 proposal 做出决策。"""
    try:
        data = request.get_json(silent=True) or {}
        req = DecideProposalRequest(**data)
    except Exception as e:
        return bad_request(f"Invalid request body: {e}")

    # other 决策必须有 edited_ops
    if req.decision == "other" and not req.edited_ops:
        return bad_request("decision=other requires edited_ops")

    try:
        svc = _get_service()
        app_svc = _get_apply_service() if req.decision in ("yes", "other") else None

        edited_ops_raw = None
        if req.edited_ops:
            edited_ops_raw = [op.model_dump() if hasattr(op, "model_dump") else op for op in req.edited_ops]

        result = svc.decide_proposal(
            session_id=session_id,
            proposal_id=proposal_id,
            decision=req.decision,
            edited_ops=edited_ops_raw,
            decided_by=req.decided_by,
            apply_service=app_svc,
        )
        return ok(result.model_dump())
    except ValueError as e:
        return bad_request(str(e))
    except RuntimeError as e:
        return fail(str(e), 500)
    except Exception as e:
        global_logger.error(f"decide_proposal 失败: {e}", exc_info=True)
        return fail(str(e))
