# tests/test_execution_broker_quote.py
"""执行侧只读契约与确定性报价器的单元测试。"""
from __future__ import annotations

import json
import sys
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path

# 领域契约不依赖 Flask；测试时给 src 一个轻量包壳，避免拉起完整应用工厂。
_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if "src" not in sys.modules:
    _src_stub = types.ModuleType("src")
    _src_stub.__path__ = [str(_BACKEND_ROOT / "src")]
    sys.modules["src"] = _src_stub

from src.domain.execution.contracts import (
    AssetRef,
    BillingUnit,
    Capability,
    ContractError,
    CostModel,
    EngineType,
    ExecutionPolicy,
    JobSpec,
    JobStatus,
    QuoteRequest,
    Receipt,
    RejectionCode,
    Stage,
    contract_to_dict,
    hash_params,
)
from src.domain.execution.quote_engine import quote

_FIXED_NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def make_local_capability(**overrides: object) -> Capability:
    defaults: dict[str, object] = {
        "capability_id": "local-sdxl",
        "engine_type": EngineType.COMFYUI,
        "provider": None,
        "template_id": "tpl-local",
        "param_schema_id": "schema-local",
        "media_type": "image",
        "task_type": "txt2img",
        "model_family": "sdxl",
        "min_vram_mb": 8000,
        "estimated_time_sec": 40,
        "quality_score": 5.0,
        "max_batch": 4,
        "max_width": 2048,
        "max_height": 2048,
        "cost_model": CostModel(BillingUnit.HOUR, 0.03),
        "warm": True,
        "available": True,
        "parallel_batch": 1,
        "cold_start_sec": 20,
        "tags": ("anime",),
        "asset_refs": (AssetRef("checkpoint", "sdxl.safetensors"),),
        "deterministic": True,
        "gpu_node_id": "gpu-0",
        "slot_id": "slot-0",
    }
    defaults.update(overrides)
    return Capability(**defaults)


def make_cloud_capability(**overrides: object) -> Capability:
    defaults: dict[str, object] = {
        "capability_id": "cloud-novelai",
        "engine_type": EngineType.CLOUD,
        "provider": "novelai",
        "template_id": None,
        "param_schema_id": "schema-cloud",
        "media_type": "image",
        "task_type": "txt2img",
        "model_family": "novelai",
        "min_vram_mb": 0,
        "estimated_time_sec": 20,
        "quality_score": 8.5,
        "max_batch": 4,
        "max_width": 2048,
        "max_height": 2048,
        "cost_model": CostModel(BillingUnit.IMAGE, 0.04),
        "warm": True,
        "available": True,
        "parallel_batch": 2,
        "cold_start_sec": 0,
        "tags": ("anime", "illustration"),
        "asset_refs": (),
        "deterministic": False,
        "gpu_node_id": None,
        "slot_id": None,
    }
    defaults.update(overrides)
    return Capability(**defaults)


def make_request(**overrides: object) -> QuoteRequest:
    defaults: dict[str, object] = {
        "request_id": "req-1",
        "stage": Stage.DRAFT,
        "policy": ExecutionPolicy.COST_FIRST,
        "style_tags": ("anime",),
    }
    defaults.update(overrides)
    return QuoteRequest(**defaults)


class CostModelTest(unittest.TestCase):
    def test_billing_units(self) -> None:
        self.assertAlmostEqual(
            CostModel(BillingUnit.IMAGE, 0.04).estimate(batch_size=3, elapsed_sec=10),
            0.12,
        )
        self.assertAlmostEqual(
            CostModel(BillingUnit.SECOND, 0.001).estimate(batch_size=1, elapsed_sec=10),
            0.01,
        )
        self.assertAlmostEqual(
            CostModel(BillingUnit.HOUR, 0.03).estimate(batch_size=1, elapsed_sec=3600),
            0.03,
        )
        self.assertAlmostEqual(
            CostModel(BillingUnit.JOB, 0.5).estimate(batch_size=4, elapsed_sec=100),
            0.5,
        )

    def test_minimum_charge(self) -> None:
        self.assertAlmostEqual(
            CostModel(BillingUnit.IMAGE, 0.04, minimum_usd=0.5).estimate(
                batch_size=1,
                elapsed_sec=10,
            ),
            0.5,
        )


class QuotePolicyTest(unittest.TestCase):
    def test_draft_prefers_local_cost(self) -> None:
        result = quote(
            make_request(stage=Stage.DRAFT, policy=ExecutionPolicy.COST_FIRST),
            [make_local_capability(), make_cloud_capability()],
            now=_FIXED_NOW,
        )
        self.assertEqual(result.recommended_plan_id, result.plans[0].plan_id)
        self.assertEqual(result.plans[0].capability_id, "local-sdxl")
        self.assertIn("LOWEST_COST", result.plans[0].reason_codes)

    def test_final_prefers_cloud_quality(self) -> None:
        result = quote(
            make_request(
                request_id="req-final",
                stage=Stage.FINAL,
                policy=ExecutionPolicy.QUALITY_FIRST,
            ),
            [make_local_capability(), make_cloud_capability()],
            now=_FIXED_NOW,
        )
        self.assertEqual(result.plans[0].capability_id, "cloud-novelai")
        self.assertIn("HIGHEST_QUALITY", result.plans[0].reason_codes)

    def test_local_only_filters_cloud(self) -> None:
        result = quote(
            make_request(policy=ExecutionPolicy.LOCAL_ONLY),
            [make_local_capability(), make_cloud_capability()],
            now=_FIXED_NOW,
        )
        self.assertEqual([plan.capability_id for plan in result.plans], ["local-sdxl"])
        self.assertEqual(
            [rejection.code for rejection in result.rejected],
            [self._rejection_code("engine_policy")],
        )

    def test_cloud_only_filters_local(self) -> None:
        result = quote(
            make_request(policy=ExecutionPolicy.CLOUD_ONLY),
            [make_local_capability(), make_cloud_capability()],
            now=_FIXED_NOW,
        )
        self.assertEqual([plan.capability_id for plan in result.plans], ["cloud-novelai"])

    def test_budget_rejects_cloud(self) -> None:
        result = quote(
            make_request(
                request_id="req-budget",
                policy=ExecutionPolicy.CLOUD_ONLY,
                budget_usd=0.01,
            ),
            [make_cloud_capability()],
            now=_FIXED_NOW,
        )
        self.assertEqual(result.plans, ())
        self.assertEqual(
            [rejection.code for rejection in result.rejected],
            [self._rejection_code("budget")],
        )

    def test_deadline_rejects_slow_local(self) -> None:
        result = quote(
            make_request(
                request_id="req-deadline",
                policy=ExecutionPolicy.LOCAL_ONLY,
                deadline_sec=30,
            ),
            [make_local_capability()],
            now=_FIXED_NOW,
        )
        self.assertEqual(result.plans, ())
        self.assertEqual(
            [rejection.code for rejection in result.rejected],
            [self._rejection_code("deadline")],
        )

    def test_resolution_and_batch_limits(self) -> None:
        result = quote(
            make_request(
                request_id="req-res",
                policy=ExecutionPolicy.LOCAL_ONLY,
                width=4096,
            ),
            [make_local_capability(max_width=1024, max_height=1024)],
            now=_FIXED_NOW,
        )
        self.assertEqual(result.plans, ())
        self.assertEqual(
            [rejection.code for rejection in result.rejected],
            [self._rejection_code("resolution_limit")],
        )

        result = quote(
            make_request(
                request_id="req-batch",
                policy=ExecutionPolicy.LOCAL_ONLY,
                batch_size=8,
            ),
            [make_local_capability(max_batch=4)],
            now=_FIXED_NOW,
        )
        self.assertEqual(result.plans, ())
        self.assertEqual(
            [rejection.code for rejection in result.rejected],
            [self._rejection_code("batch_limit")],
        )

    def test_preferred_and_style_bonus(self) -> None:
        preferred = make_local_capability(capability_id="local-preferred", tags=("realistic",))
        styled = make_local_capability(capability_id="local-styled", tags=("anime",))
        result = quote(
            make_request(preferred_capability_ids=("local-preferred",)),
            [preferred, styled],
            now=_FIXED_NOW,
        )
        self.assertEqual(result.plans[0].capability_id, "local-preferred")
        self.assertIn("PREFERRED", result.plans[0].reason_codes)

        result = quote(
            make_request(style_tags=("anime",)),
            [preferred, styled],
            now=_FIXED_NOW,
        )
        self.assertEqual(result.plans[0].capability_id, "local-styled")
        self.assertIn("STYLE_MATCH", result.plans[0].reason_codes)

    def test_no_candidates_still_returns_rejections(self) -> None:
        result = quote(
            make_request(policy=ExecutionPolicy.LOCAL_ONLY),
            [make_cloud_capability()],
            now=_FIXED_NOW,
        )
        self.assertEqual(result.plans, ())
        self.assertIsNone(result.recommended_plan_id)
        self.assertEqual(len(result.rejected), 1)

    def test_excluded_unavailable_quality_floor(self) -> None:
        result = quote(
            make_request(excluded_capability_ids=("local-sdxl",)),
            [make_local_capability(), make_cloud_capability()],
            now=_FIXED_NOW,
        )
        self.assertEqual(result.plans[0].capability_id, "cloud-novelai")
        self.assertEqual(
            [rejection.code for rejection in result.rejected],
            [RejectionCode.EXCLUDED],
        )

        result = quote(
            make_request(policy=ExecutionPolicy.LOCAL_ONLY),
            [make_local_capability(available=False)],
            now=_FIXED_NOW,
        )
        self.assertEqual(
            [rejection.code for rejection in result.rejected],
            [RejectionCode.UNAVAILABLE],
        )

        result = quote(
            make_request(policy=ExecutionPolicy.LOCAL_ONLY, quality_floor=7.0),
            [make_local_capability()],
            now=_FIXED_NOW,
        )
        self.assertEqual(
            [rejection.code for rejection in result.rejected],
            [RejectionCode.QUALITY_FLOOR],
        )

    def test_duplicate_capability_and_bad_top_k(self) -> None:
        with self.assertRaises(ContractError):
            quote(make_request(), [make_local_capability(), make_local_capability()])
        with self.assertRaises(ContractError):
            quote(make_request(), [make_local_capability()], top_k=0)

    @staticmethod
    def _rejection_code(value: str) -> RejectionCode:
        return RejectionCode(value)


class QuoteDeterminismTest(unittest.TestCase):
    def test_stable_ids_and_order(self) -> None:
        local = make_local_capability()
        cloud = make_cloud_capability()
        first = quote(make_request(), [local, cloud], now=_FIXED_NOW)
        second = quote(make_request(), [cloud, local], now=_FIXED_NOW)
        self.assertEqual(first.quote_id, second.quote_id)
        self.assertEqual(
            [plan.plan_id for plan in first.plans],
            [plan.plan_id for plan in second.plans],
        )
        self.assertEqual(
            [plan.capability_id for plan in first.plans],
            ["local-sdxl", "cloud-novelai"],
        )

    def test_request_change_changes_quote_id(self) -> None:
        capabilities = [make_local_capability(), make_cloud_capability()]
        first = quote(make_request(), capabilities, now=_FIXED_NOW)
        second = quote(make_request(request_id="req-2"), capabilities, now=_FIXED_NOW)
        self.assertNotEqual(first.quote_id, second.quote_id)

    def test_serialization_contains_no_enum_objects(self) -> None:
        result = quote(
            make_request(),
            [make_local_capability(), make_cloud_capability()],
            now=_FIXED_NOW,
        )
        payload = contract_to_dict(result)
        encoded = json.dumps(payload, ensure_ascii=False)
        self.assertIn('"engine_type": "comfyui"', encoded)
        self.assertIn('"stage": "draft"', encoded)
        self.assertEqual(payload["generated_at"], _FIXED_NOW.isoformat())


class ContractValidationTest(unittest.TestCase):
    def test_invalid_request(self) -> None:
        with self.assertRaises(ContractError):
            QuoteRequest("", Stage.DRAFT, ExecutionPolicy.COST_FIRST)
        with self.assertRaises(ContractError):
            make_request(width=0)

    def test_invalid_capability(self) -> None:
        with self.assertRaises(ContractError):
            make_local_capability(quality_score=11)
        with self.assertRaises(ContractError):
            make_local_capability(engine_type=EngineType.CLOUD, provider=None)

    def test_params_hash_is_order_insensitive(self) -> None:
        first = hash_params({"b": 2, "a": {"d": 4, "c": 3}})
        second = hash_params({"a": {"c": 3, "d": 4}, "b": 2})
        self.assertEqual(first, second)
        self.assertTrue(first.startswith("sha256:"))
        self.assertNotEqual(first, hash_params({"a": 1}))

    def test_job_and_receipt_round_trip(self) -> None:
        job = JobSpec(
            job_id="job-1",
            request_id="req-1",
            plan_id="p_1",
            capability_id="local-sdxl",
            workflow_version="wf-v1",
            param_schema_version="schema-v1",
            params={"prompt": "x", "seed": 42},
            seed=42,
        )
        receipt = Receipt(
            job_id=job.job_id,
            plan_id=job.plan_id,
            capability_id=job.capability_id,
            status=JobStatus.COMPLETED,
            engine_type=EngineType.COMFYUI,
            provider=None,
            gpu_node_id="gpu-0",
            workflow_version=job.workflow_version,
            param_schema_version=job.param_schema_version,
            params_hash=job.params_hash,
            attempt=1,
            actual_cost_usd=0.001,
            actual_time_sec=42,
            seed=42,
        )
        self.assertEqual(receipt.params_hash, job.params_hash)
        payload = contract_to_dict(receipt)
        json.dumps(payload, ensure_ascii=False)
        self.assertEqual(payload["status"], "completed")


if __name__ == "__main__":
    unittest.main()
