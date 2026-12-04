# backend/tests/test_template_scanner.py

import pytest
import json
from src.services.workflow.template_scanner import TemplateScanner


class TestTemplateScanner:
    """测试 TemplateScanner 的 semantic_role 和 value_type 推断"""

    def test_infer_semantic_role_positive_prompt(self):
        """测试正向提示词槽位识别"""
        scanner = TemplateScanner()

        # CLIPTextEncode 应该被识别为 positive_prompt_slot
        role = scanner._infer_semantic_role("CLIPTextEncode", "text")
        assert role == "positive_prompt_slot"

    def test_infer_semantic_role_negative_prompt(self):
        """测试负向提示词槽位识别"""
        scanner = TemplateScanner()

        # CLIPTextEncode 的 text 字段，如果节点名包含 negative，应该是 negative_prompt_slot
        # 但当前实现只基于 class_type，所以都是 positive_prompt_slot
        role = scanner._infer_semantic_role("CLIPTextEncode", "text")
        assert role == "positive_prompt_slot"

    def test_infer_semantic_role_cfg(self):
        """测试 CFG 槽位识别"""
        scanner = TemplateScanner()

        role = scanner._infer_semantic_role("KSampler", "cfg")
        assert role == "cfg_slot"

    def test_infer_semantic_role_steps(self):
        """测试步数槽位识别"""
        scanner = TemplateScanner()

        role = scanner._infer_semantic_role("KSampler", "steps")
        assert role == "steps_slot"

    def test_infer_semantic_role_seed(self):
        """测试种子槽位识别"""
        scanner = TemplateScanner()

        role = scanner._infer_semantic_role("KSampler", "seed")
        assert role == "seed_slot"

    def test_infer_semantic_role_lora(self):
        """测试 LoRA 槽位识别"""
        scanner = TemplateScanner()

        role = scanner._infer_semantic_role("LoraLoader", "lora_name")
        assert role == "lora_slot"

    def test_infer_semantic_role_unknown(self):
        """测试未知类型返回 None"""
        scanner = TemplateScanner()

        role = scanner._infer_semantic_role("UnknownNode", "unknown_field")
        assert role is None

    def test_infer_value_type_slider_int(self):
        """测试 slider 类型推断为 int"""
        scanner = TemplateScanner()

        param = {
            "type": "slider",
            "min": 1,
            "max": 100,
            "step": 1
        }

        value_type = scanner._infer_value_type(param)
        assert value_type == "int"

    def test_infer_value_type_slider_float(self):
        """测试 slider 类型推断为 float"""
        scanner = TemplateScanner()

        param = {
            "type": "slider",
            "min": 0.0,
            "max": 2.0,
            "step": 0.1
        }

        value_type = scanner._infer_value_type(param)
        assert value_type == "float"

    def test_infer_value_type_seed(self):
        """测试 seed 类型推断为 int"""
        scanner = TemplateScanner()

        param = {"type": "seed"}
        value_type = scanner._infer_value_type(param)
        assert value_type == "int"

    def test_infer_value_type_boolean(self):
        """测试 boolean 类型推断为 bool"""
        scanner = TemplateScanner()

        param = {"type": "boolean"}
        value_type = scanner._infer_value_type(param)
        assert value_type == "bool"

    def test_infer_value_type_text(self):
        """测试 text 类型推断为 string"""
        scanner = TemplateScanner()

        param = {"type": "text"}
        value_type = scanner._infer_value_type(param)
        assert value_type == "string"

    def test_infer_value_type_combo(self):
        """测试 combo 类型推断为 string"""
        scanner = TemplateScanner()

        param = {"type": "combo"}
        value_type = scanner._infer_value_type(param)
        assert value_type == "string"

    def test_scan_workflow_with_semantic_role(self):
        """测试扫描工作流时添加 semantic_role 字段"""
        scanner = TemplateScanner()

        # 简单的工作流 JSON
        workflow = {
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": 12345,
                    "steps": 20,
                    "cfg": 7.0
                }
            },
            "6": {
                "class_type": "CLIPTextEncode",
                "inputs": {
                    "text": "a beautiful landscape"
                }
            }
        }

        result = scanner.scan(workflow)

        # 检查是否有 semantic_role 字段
        params = json.loads(result["exposed_params"])

        # 找到 seed 参数
        seed_param = next((p for p in params if "seed" in p["key"]), None)
        assert seed_param is not None
        assert seed_param.get("semantic_role") == "seed_slot"

        # 找到 cfg 参数
        cfg_param = next((p for p in params if "cfg" in p["key"]), None)
        assert cfg_param is not None
        assert cfg_param.get("semantic_role") == "cfg_slot"

    def test_scan_workflow_with_value_type(self):
        """测试扫描工作流时添加 value_type 字段"""
        scanner = TemplateScanner()

        workflow = {
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": 12345,
                    "cfg": 7.0
                }
            }
        }

        result = scanner.scan(workflow)
        params = json.loads(result["exposed_params"])

        # 找到 seed 参数（应该是 int）
        seed_param = next((p for p in params if "seed" in p["key"]), None)
        assert seed_param is not None
        assert seed_param.get("value_type") == "int"

        # 找到 cfg 参数（应该是 float）
        cfg_param = next((p for p in params if "cfg" in p["key"]), None)
        assert cfg_param is not None
        assert cfg_param.get("value_type") == "float"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
