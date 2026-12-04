"""WorkflowNodeEnumerator 单元测试
覆盖: 正常枚举 / mute+bypass / 虚拟UI排除 / 子图 / 分组 / 空输入
"""
import sys
import os
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

# 不触发 NVML monkey patch
os.environ.setdefault('LPPORT_TEST', '1')


@pytest.fixture
def basic_frontend_wf():
    """标准前端格式工作流: 含 normal/mute/bypass 三种模式节点"""
    return {
        "nodes": [
            {"id": 1, "type": "CheckpointLoaderSimple", "mode": 0,
             "widgets_values": ["sd_xl_base.safetensors"]},
            {"id": 2, "type": "CLIPTextEncode", "mode": 0,
             "widgets_values": ["a cat"]},
            {"id": 3, "type": "KSampler", "mode": 0,
             "widgets_values": [123, 20, 7.0]},
            {"id": 4, "type": "VAEDecode", "mode": 0},
            {"id": 5, "type": "SaveImage", "mode": 0},
            # mute node — 应被枚举
            {"id": 6, "type": "FaceObfuscator", "mode": 2,
             "widgets_values": [10, 1.05]},
            # bypass node — 应被枚举
            {"id": 7, "type": "ImageRoleLabels", "mode": 4,
             "widgets_values": ["角色1"]},
            # 虚拟 UI 节点 — 应被排除
            {"id": 8, "type": "Note", "mode": 0},
            {"id": 9, "type": "Reroute", "mode": 0},
        ],
        "links": [],
        "groups": [],
    }


@pytest.fixture
def wf_with_subgraphs():
    """含子图 (definitions) 的工作流"""
    return {
        "nodes": [
            {"id": 1, "type": "LoadImage", "mode": 0},
        ],
        "links": [],
        "definitions": {
            "sub_face": [
                {"id": 10, "type": "FaceObfuscator", "mode": 0},
                {"id": 11, "type": "LoadImage", "mode": 0},
            ],
            "sub_text": [
                {"id": 12, "type": "PromptText", "mode": 0},
            ],
        },
    }


@pytest.fixture
def wf_with_groups():
    """含分组 (groups) 的工作流"""
    return {
        "nodes": [
            {"id": 1, "type": "LoadImage", "mode": 0},
        ],
        "links": [],
        "groups": [
            {"nodes": [
                {"id": 20, "type": "StringListMerge", "mode": 2},
            ]},
        ],
    }


# ── 测试 ──

class TestWorkflowNodeEnumerator:
    """测试确定性节点枚举"""

    def test_basic_enumeration(self, basic_frontend_wf):
        """基本枚举: 全部非虚拟节点应被检出"""
        from src.services.workflow.workflow_node_enumerator import WorkflowNodeEnumerator

        result = WorkflowNodeEnumerator.enumerate(basic_frontend_wf)

        # 9 个节点 - 2 虚拟 = 7 个有效节点
        assert result.total_nodes == 7
        assert result.unique_class_types >= 6

        # 所有功能性 class_type 应存在
        cts = set(result.entries.keys())
        assert "CheckpointLoaderSimple" in cts
        assert "CLIPTextEncode" in cts
        assert "KSampler" in cts
        assert "VAEDecode" in cts
        assert "SaveImage" in cts
        assert "FaceObfuscator" in cts  # mute
        assert "ImageRoleLabels" in cts  # bypass

        # 虚拟节点应被排除
        assert "Note" not in cts
        assert "Reroute" not in cts

    def test_mute_bypass_included(self, basic_frontend_wf):
        """mute (mode=2) 和 bypass (mode=4) 节点必须保留"""
        from src.services.workflow.workflow_node_enumerator import WorkflowNodeEnumerator

        result = WorkflowNodeEnumerator.enumerate(basic_frontend_wf)

        face = result.entries.get("FaceObfuscator")
        assert face is not None, "mute 节点不应丢失"
        assert face.count == 1
        assert face.modes == ["mute"]

        labels = result.entries.get("ImageRoleLabels")
        assert labels is not None, "bypass 节点不应丢失"
        assert labels.count == 1
        assert labels.modes == ["bypass"]

    def test_virtual_ui_excluded(self, basic_frontend_wf):
        """虚拟 UI 节点 (Note, Reroute) 应被排除"""
        from src.services.workflow.workflow_node_enumerator import WorkflowNodeEnumerator

        result = WorkflowNodeEnumerator.enumerate(basic_frontend_wf)

        for ct in result.entries.keys():
            assert ct not in WorkflowNodeEnumerator.VIRTUAL_UI_NODES

    def test_subgraphs(self, wf_with_subgraphs):
        """子图 (definitions) 内的节点应被枚举"""
        from src.services.workflow.workflow_node_enumerator import WorkflowNodeEnumerator

        result = WorkflowNodeEnumerator.enumerate(wf_with_subgraphs)

        # LoadImage 出现 2 次 (顶层 + 子图)
        li = result.entries.get("LoadImage")
        assert li is not None
        assert li.count == 2
        assert "top_level" in li.locations
        assert any("definition" in loc for loc in li.locations)

        # FaceObfuscator 来自子图
        face = result.entries.get("FaceObfuscator")
        assert face is not None
        assert face.count == 1

        # PromptText 来自子图
        pt = result.entries.get("PromptText")
        assert pt is not None
        assert pt.count == 1

    def test_groups(self, wf_with_groups):
        """分组 (groups) 内的节点应被枚举"""
        from src.services.workflow.workflow_node_enumerator import WorkflowNodeEnumerator

        result = WorkflowNodeEnumerator.enumerate(wf_with_groups)

        slm = result.entries.get("StringListMerge")
        assert slm is not None, "分组内节点不应丢失"
        assert slm.count == 1
        assert "group" in slm.locations

    def test_empty_input(self):
        """空输入不应抛异常"""
        from src.services.workflow.workflow_node_enumerator import WorkflowNodeEnumerator

        # None
        result = WorkflowNodeEnumerator.enumerate(None)
        assert result.total_nodes == 0

        # 空 dict
        result = WorkflowNodeEnumerator.enumerate({})
        assert result.total_nodes == 0

        # 空 nodes
        result = WorkflowNodeEnumerator.enumerate({"nodes": []})
        assert result.total_nodes == 0

    def test_get_all_class_types(self, basic_frontend_wf):
        """便捷方法 get_all_class_types"""
        from src.services.workflow.workflow_node_enumerator import WorkflowNodeEnumerator

        cts = WorkflowNodeEnumerator.get_all_class_types(basic_frontend_wf)
        assert isinstance(cts, set)
        assert "CheckpointLoaderSimple" in cts
        assert "FaceObfuscator" in cts  # mute
        assert "Note" not in cts       # virtual

    def test_raw_nodes_field(self, basic_frontend_wf):
        """raw_nodes 字段应包含所有非虚拟节点的完整数据"""
        from src.services.workflow.workflow_node_enumerator import WorkflowNodeEnumerator

        result = WorkflowNodeEnumerator.enumerate(basic_frontend_wf)
        assert len(result.raw_nodes) == result.total_nodes

        # 每个 raw_node 应有 type 和 widgets_values
        for rn in result.raw_nodes:
            assert "type" in rn or "class_type" in rn

    def test_links_preserved(self, basic_frontend_wf):
        """links 应被保留"""
        from src.services.workflow.workflow_node_enumerator import WorkflowNodeEnumerator

        result = WorkflowNodeEnumerator.enumerate(basic_frontend_wf)
        assert result.links == basic_frontend_wf["links"]

    def test_virtual_ui_derivatives_excluded(self):
        """虚拟 UI 衍生变体 (Reroute|pysssss) 应被排除"""
        from src.services.workflow.workflow_node_enumerator import WorkflowNodeEnumerator

        wf = {
            "nodes": [
                {"id": 1, "type": "Reroute|pysssss", "mode": 0},
                {"id": 2, "type": "Note|someplugin", "mode": 0},
                {"id": 3, "type": "CheckpointLoaderSimple", "mode": 0},
            ],
            "links": [],
        }

        result = WorkflowNodeEnumerator.enumerate(wf)
        cts = set(result.entries.keys())
        assert "Reroute|pysssss" not in cts, "管道符虚拟 UI 变体不应漏网"
        assert "Note|someplugin" not in cts
        assert "CheckpointLoaderSimple" in cts


class TestReverseIndex:
    """测试 EnvAlignmentService 反向索引构建"""

    def test_url_key_lookup_fix(self):
        """验证 URL 键查找 bug 已修复: class_type 可通过反向索引找到"""
        from src.services.cluster.env_alignment import EnvAlignmentService

        # 清除缓存
        EnvAlignmentService._cached_node_map = None
        EnvAlignmentService._cached_reverse_index = None

        # 获取反向索引
        ri = EnvAlignmentService._get_reverse_index()

        # PlaySound|pysssss 必须在反向索引中
        assert "PlaySound|pysssss" in ri, (
            "PlaySound|pysssss 应在反向索引中 — URL键查找bug应已修复"
        )

        # 验证返回格式
        matches = ri["PlaySound|pysssss"]
        assert len(matches) > 0
        assert matches[0][0].startswith("https://github.com/")

    def test_resolve_playsound(self):
        """resolve_missing_node_hint 应对 PlaySound|pysssss 返回有效 git_url"""
        from src.services.cluster.env_alignment import EnvAlignmentService

        EnvAlignmentService._cached_node_map = None
        EnvAlignmentService._cached_reverse_index = None

        result = EnvAlignmentService.resolve_missing_node_hint("PlaySound|pysssss")
        assert result["git_url"] is not None, (
            f"PlaySound|pysssss 应有 git_url, 实际: {result}"
        )
        assert "ComfyUI-Custom-Scripts" in result["git_url"]

    def test_fallback_for_unknown_type(self):
        """未知 class_type 应走启发式降级, 不应崩溃"""
        from src.services.cluster.env_alignment import EnvAlignmentService

        result = EnvAlignmentService.resolve_missing_node_hint("CompletelyFakeNodeType12345")
        assert "hint" in result
        assert result["git_url"] is None  # 完全未知, 无 git_url


class TestEnumerationIntegration:
    """枚举器 → 诊断链路集成测试"""

    def test_enumerator_feeds_analyzer(self):
        """EnumerationResult 应可被 WorkflowAnalyzer 消费"""
        from src.services.workflow.workflow_node_enumerator import WorkflowNodeEnumerator
        from src.services.workflow.workflow_analyzer import WorkflowAnalyzer

        wf = {
            "nodes": [
                {"id": 1, "type": "CheckpointLoaderSimple", "mode": 0,
                 "widgets_values": ["real_model.safetensors"]},
                {"id": 2, "type": "LoraLoader", "mode": 0,
                 "widgets_values": ["my_lora.safetensors", 1.0, 1.0]},
                {"id": 3, "type": "VAELoader", "mode": 0,
                 "widgets_values": ["my_vae.safetensors"]},
            ],
            "links": [],
        }

        enum_result = WorkflowNodeEnumerator.enumerate(wf)
        assets = WorkflowAnalyzer.extract_required_assets(enum_result)

        assert "real_model.safetensors" in assets["checkpoints"]
        assert "my_lora.safetensors" in assets["loras"]
        assert "my_vae.safetensors" in assets["vae"]
