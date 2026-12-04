"""
blueprint_sanitizer 单元测试

覆盖五类清洗规则：幻影道具 / 穿搭强迫症 / 多余人称 / 环境乱入 / SDXL 污染词
"""

import pytest

# 把 functional 目录加入路径以便导入插件
import sys
from pathlib import Path
_functional = Path(__file__).parent.parent
if str(_functional) not in sys.path:
    sys.path.insert(0, str(_functional))

from visual_blueprint_system.blueprint_sanitizer.core.sanitizer import SanitizerEngine


# =============================================================================
# Fixtures
# =============================================================================

def _base_blueprint(**overrides):
    """构建最小有效 IR，支持局部覆盖。"""
    bp = {
        "meta": {
            "source_type": "image",
            "task_mode": "general",
            "language": "zh",
            "version": "1.0.0",
            "created_at": "2026-05-17T00:00:00Z",
            "producer_node": "vision_blueprint_node",
        },
        "panoramic_narrative": {
            "cn": "一位银发少女站在赛博废墟中，赤足踩在金属地面上。",
            "en": "A silver-haired girl stands barefoot in cyber ruins.",
        },
        "dimension_narratives": {
            "entity_count": {"cn": "只有一位角色", "en": "single character"},
            "character": {"cn": "银发少女", "en": "silver-haired girl"},
            "composition": {"cn": "竖构图", "en": "vertical"},
            "pose": {"cn": "站立", "en": "standing"},
            "outfit": {"cn": "深蓝骑士装束", "en": "dark blue knight attire"},
            "scene": {"cn": "赛博废墟", "en": "cyber ruins"},
            "lighting": {"cn": "逆光", "en": "backlight"},
            "style": {"cn": "数字插画", "en": "digital illustration"},
            "director_notes": {"cn": "", "en": ""},
        },
        "fact_card": {
            "subjects": [{
                "id": "s1",
                "role": "primary",
                "position": "center",
                "subject_type": "person",
                "face_classification": "A",
                "face_classification_reason": "full face visible",
                "occluder_name": None,
                "back_view": False,
                "visible_features": ["hair", "face", "body"],
                "safe_face_description_zh": "银长发，紫色眼眸",
                "safe_face_description_sdxl": ["long silver hair", "purple eyes"],
                "appearance": {
                    "hair": "long silver hair",
                    "outfit": "dark blue knight attire, 黑色手提包, 高跟鞋",
                    "accessories": ["黑色手提包", "手机", "银色耳环"],
                },
                "pose": {"body_pose": "standing", "hand_strategy": "at sides"},
                "props": [],
            }],
            "scene": {"cn": "赛博废墟，远处有一扇门和一扇窗户", "en": "cyber ruins with a door and window"},
            "lighting": {"cn": "逆光", "en": "backlight", "allowed_blur_targets": ["前景花卉虚化"]},
            "style": {"cn": "数字插画", "en": "digital illustration"},
        },
        "provenance": {},
        "safety": {},
    }
    for k, v in overrides.items():
        if isinstance(v, dict) and isinstance(bp.get(k), dict):
            bp[k].update(v)
        else:
            bp[k] = v
    return bp


@pytest.fixture
def engine():
    return SanitizerEngine()


# =============================================================================
# 1. 幽灵道具清洗
# =============================================================================

class TestPhantomProps:
    def test_removes_phantom_accessories(self, engine):
        bp = _base_blueprint()
        cleaned, report = engine.sanitize(bp, {"phantom_props": True, "anatomy_forcing": False,
                                                "entity_count": False, "environment_intrusion": False,
                                                "sdxl_pollution": False})

        accessories = cleaned["fact_card"]["subjects"][0]["appearance"]["accessories"]
        assert "黑色手提包" not in accessories
        assert "手机" not in accessories
        assert "银色耳环" in accessories  # 非幻觉词应保留
        assert any(a["rule"] == "phantom_props" for a in report["actions"])

    def test_removes_phantom_from_outfit(self, engine):
        bp = _base_blueprint()
        cleaned, report = engine.sanitize(bp, {"phantom_props": True, "anatomy_forcing": False,
                                                "entity_count": False, "environment_intrusion": False,
                                                "sdxl_pollution": False})

        outfit = cleaned["fact_card"]["subjects"][0]["appearance"]["outfit"]
        assert "黑色手提包" not in outfit

    def test_no_false_positive(self, engine):
        """不含幻觉词的 IR 不应被修改。"""
        bp = _base_blueprint()
        bp["fact_card"]["subjects"][0]["appearance"]["accessories"] = ["银色耳环", "项链"]
        bp["fact_card"]["subjects"][0]["appearance"]["outfit"] = "dark blue knight attire"

        cleaned, report = engine.sanitize(bp, {"phantom_props": True, "anatomy_forcing": False,
                                                "entity_count": False, "environment_intrusion": False,
                                                "sdxl_pollution": False})
        assert report["total_actions"] == 0


# =============================================================================
# 2. 穿搭强迫症清洗
# =============================================================================

class TestAnatomyForcing:
    def test_barefoot_removes_footwear(self, engine):
        """叙事有赤足 → 剔除 outfit 中的高跟鞋。"""
        bp = _base_blueprint()
        cleaned, report = engine.sanitize(bp, {"phantom_props": False, "anatomy_forcing": True,
                                                "entity_count": False, "environment_intrusion": False,
                                                "sdxl_pollution": False})

        outfit = cleaned["fact_card"]["subjects"][0]["appearance"]["outfit"]
        assert "高跟鞋" not in outfit
        assert any(a["rule"] == "anatomy_forcing" for a in report["actions"])

    def test_no_barefoot_keeps_footwear(self, engine):
        """叙事无赤足 → 高跟鞋保留。"""
        bp = _base_blueprint()
        bp["panoramic_narrative"]["cn"] = "一位银发少女站在赛博废墟中，脚穿长靴。"
        bp["panoramic_narrative"]["en"] = "A silver-haired girl stands wearing boots in cyber ruins."

        cleaned, report = engine.sanitize(bp, {"phantom_props": False, "anatomy_forcing": True,
                                                "entity_count": False, "environment_intrusion": False,
                                                "sdxl_pollution": False})

        outfit = cleaned["fact_card"]["subjects"][0]["appearance"]["outfit"]
        assert "高跟鞋" in outfit  # 没有赤足指示词，不应剔除

    def test_prosthetic_in_non_mecha_removed(self, engine):
        """非机甲场景出现义肢 → 剔除。"""
        bp = _base_blueprint()
        bp["fact_card"]["subjects"][0]["appearance"]["outfit"] = "dark blue knight attire, 机械臂"
        # 场景是"赛博废墟"所以不会被剔除... 让我改成非赛博场景
        bp["panoramic_narrative"]["cn"] = "一位银发少女站在森林中，赤足。"
        bp["panoramic_narrative"]["en"] = "A girl stands in a forest, barefoot."
        bp["dimension_narratives"]["scene"]["cn"] = "森林"
        bp["dimension_narratives"]["scene"]["en"] = "forest"
        bp["fact_card"]["scene"]["cn"] = "森林"
        bp["fact_card"]["scene"]["en"] = "forest"
        bp["dimension_narratives"]["entity_count"]["cn"] = "只有一位角色"
        bp["dimension_narratives"]["entity_count"]["en"] = "single character"

        cleaned, report = engine.sanitize(bp, {"phantom_props": False, "anatomy_forcing": True,
                                                "entity_count": False, "environment_intrusion": False,
                                                "sdxl_pollution": False})

        outfit = cleaned["fact_card"]["subjects"][0]["appearance"]["outfit"]
        assert "机械臂" not in outfit

    def test_prosthetic_in_mecha_kept(self, engine):
        """机甲/赛博场景的机械臂 → 保留。"""
        bp = _base_blueprint()
        bp["fact_card"]["subjects"][0]["appearance"]["outfit"] = "dark blue knight attire, 机械臂"

        cleaned, report = engine.sanitize(bp, {"phantom_props": False, "anatomy_forcing": True,
                                                "entity_count": False, "environment_intrusion": False,
                                                "sdxl_pollution": False})
        # 赛博场景，机械臂不应被剔除
        outfit = cleaned["fact_card"]["subjects"][0]["appearance"]["outfit"]
        assert "机械臂" in outfit


# =============================================================================
# 3. 多余人称清洗
# =============================================================================

class TestEntityCount:
    def test_drop_extra_subjects_when_count_is_one(self, engine):
        bp = _base_blueprint()
        bp["fact_card"]["subjects"].append({
            "id": "s2",
            "role": "secondary",
            "position": "background",
            "subject_type": "person",
            "face_classification": "C",
            "face_classification_reason": "face not visible",
            "occluder_name": None,
            "back_view": True,
            "visible_features": [],
            "safe_face_description_zh": "",
            "safe_face_description_sdxl": [],
            "appearance": {"hair": "", "outfit": "", "accessories": []},
            "pose": {"body_pose": "", "hand_strategy": ""},
            "props": [],
        })

        cleaned, report = engine.sanitize(bp, {"phantom_props": False, "anatomy_forcing": False,
                                                "entity_count": True, "environment_intrusion": False,
                                                "sdxl_pollution": False})

        assert len(cleaned["fact_card"]["subjects"]) == 1
        assert any(a["rule"] == "entity_count" for a in report["actions"])

    def test_two_subjects_kept_when_count_is_two(self, engine):
        bp = _base_blueprint()
        bp["dimension_narratives"]["entity_count"]["cn"] = "只有两位角色"
        bp["dimension_narratives"]["entity_count"]["en"] = "two characters"
        bp["fact_card"]["subjects"].append({
            "id": "s2", "role": "secondary", "position": "background",
            "subject_type": "person", "face_classification": "C",
            "face_classification_reason": "face not visible",
            "occluder_name": None, "back_view": True,
            "visible_features": [], "safe_face_description_zh": "",
            "safe_face_description_sdxl": [],
            "appearance": {"hair": "", "outfit": "", "accessories": []},
            "pose": {"body_pose": "", "hand_strategy": ""}, "props": [],
        })

        cleaned, report = engine.sanitize(bp, {"phantom_props": False, "anatomy_forcing": False,
                                                "entity_count": True, "environment_intrusion": False,
                                                "sdxl_pollution": False})
        assert len(cleaned["fact_card"]["subjects"]) == 2

    def test_single_subject_unchanged(self, engine):
        bp = _base_blueprint()
        cleaned, report = engine.sanitize(bp, {"phantom_props": False, "anatomy_forcing": False,
                                                "entity_count": True, "environment_intrusion": False,
                                                "sdxl_pollution": False})
        assert len(cleaned["fact_card"]["subjects"]) == 1
        assert report["total_actions"] == 0


# =============================================================================
# 4. 环境乱入清洗
# =============================================================================

class TestEnvironmentIntrusion:
    def test_removes_indoor_from_cyber_scene(self, engine):
        bp = _base_blueprint()
        cleaned, report = engine.sanitize(bp, {"phantom_props": False, "anatomy_forcing": False,
                                                "entity_count": False, "environment_intrusion": True,
                                                "sdxl_pollution": False})

        scene_cn = cleaned["fact_card"]["scene"]["cn"]
        assert "门" not in scene_cn
        assert "窗户" not in scene_cn

    def test_keeps_indoor_in_interior_scene(self, engine):
        bp = _base_blueprint()
        bp["panoramic_narrative"]["cn"] = "一位少女站在室内，赤足。"
        bp["panoramic_narrative"]["en"] = "A girl stands indoors, barefoot."
        bp["fact_card"]["scene"]["cn"] = "中世纪室内，有一扇门"
        bp["fact_card"]["scene"]["en"] = "medieval interior with a door"
        bp["dimension_narratives"]["scene"]["cn"] = "中世纪室内"
        bp["dimension_narratives"]["scene"]["en"] = "medieval interior"

        cleaned, report = engine.sanitize(bp, {"phantom_props": False, "anatomy_forcing": False,
                                                "entity_count": False, "environment_intrusion": True,
                                                "sdxl_pollution": False})
        # 室内场景不应剔除门/窗
        scene_cn = cleaned["fact_card"]["scene"]["cn"]
        assert "门" in scene_cn


# =============================================================================
# 5. SDXL 污染词清洗
# =============================================================================

class TestSDXLPollution:
    def test_removes_pollution_from_narratives(self, engine):
        bp = _base_blueprint()
        bp["panoramic_narrative"]["en"] = "A blurred girl with obscured face stands in cyber ruins."
        bp["dimension_narratives"]["character"]["en"] = "girl with blurry face"

        cleaned, report = engine.sanitize(bp, {"phantom_props": False, "anatomy_forcing": False,
                                                "entity_count": False, "environment_intrusion": False,
                                                "sdxl_pollution": True})

        pn_en = cleaned["panoramic_narrative"]["en"]
        assert "blurred" not in pn_en.lower()
        assert "obscured" not in pn_en.lower()

    def test_removes_pollution_from_safe_face_sdxl(self, engine):
        bp = _base_blueprint()
        bp["fact_card"]["subjects"][0]["safe_face_description_sdxl"] = [
            "long silver hair", "not_blurred face", "purple eyes"
        ]

        cleaned, report = engine.sanitize(bp, {"phantom_props": False, "anatomy_forcing": False,
                                                "entity_count": False, "environment_intrusion": False,
                                                "sdxl_pollution": True})

        tags = cleaned["fact_card"]["subjects"][0]["safe_face_description_sdxl"]
        assert "not_blurred face" not in tags
        assert "long silver hair" in tags
        assert "purple eyes" in tags

    def test_preserves_safe_face_description_zh(self, engine):
        """safe_face_description_zh 是有意设计的受保护字段，不应被清洗。"""
        bp = _base_blueprint()
        bp["fact_card"]["subjects"][0]["safe_face_description_zh"] = "脸部区域清晰，五官可辨"

        cleaned, _ = engine.sanitize(bp, {"phantom_props": False, "anatomy_forcing": False,
                                           "entity_count": False, "environment_intrusion": False,
                                           "sdxl_pollution": True})
        # safe_face_description_zh 中的中文面部词是正常的，不应清洗
        desc = cleaned["fact_card"]["subjects"][0]["safe_face_description_zh"]
        assert "脸部区域" in desc  # 这是正常的 A 类描述，不是污染


# =============================================================================
# 6. 全规则综合
# =============================================================================

class TestFullSanitize:
    def test_all_rules_combined(self, engine):
        """同时启用全部规则，验证产出完整性。"""
        bp = _base_blueprint()
        bp["fact_card"]["subjects"][0]["appearance"]["accessories"] = ["黑色手提包", "手机"]
        bp["fact_card"]["subjects"][0]["appearance"]["outfit"] = "dress, 高跟鞋, 黑色手提包"
        bp["panoramic_narrative"]["en"] = "A blurred girl barefoot in cyber ruins with a door."
        bp["fact_card"]["subjects"].append({
            "id": "s2", "role": "secondary", "position": "background",
            "subject_type": "person", "face_classification": "C",
            "face_classification_reason": "not visible", "occluder_name": None,
            "back_view": True, "visible_features": [],
            "safe_face_description_zh": "", "safe_face_description_sdxl": [],
            "appearance": {"hair": "", "outfit": "", "accessories": []},
            "pose": {"body_pose": "", "hand_strategy": ""}, "props": [],
        })

        cleaned, report = engine.sanitize(bp)

        # 幽灵道具清洗
        acc = cleaned["fact_card"]["subjects"][0]["appearance"]["accessories"]
        assert "黑色手提包" not in acc
        assert "手机" not in acc

        # 穿搭强迫症（赤足 → 去鞋）
        outfit = cleaned["fact_card"]["subjects"][0]["appearance"]["outfit"]
        assert "高跟鞋" not in outfit

        # 多余人称
        assert len(cleaned["fact_card"]["subjects"]) == 1

        # 环境乱入
        scene = cleaned["fact_card"]["scene"]["cn"]
        assert "门" not in scene

        # SDXL 污染词
        assert "blurred" not in cleaned["panoramic_narrative"]["en"].lower()

        # 报告完整性
        assert report["total_actions"] > 0
        assert len(report["rules_run"]) >= 4

    def test_missing_fields_handled_gracefully(self, engine):
        """空 IR 不应崩溃。"""
        bp = {"meta": {"source_type": "image"}}
        cleaned, report = engine.sanitize(bp)
        assert "meta" in cleaned
        assert report["total_actions"] == 0

    def test_no_fact_card(self, engine):
        """没有 fact_card 的 IR（如 intent_blueprint 产出）应安全跳过。"""
        bp = {
            "meta": {"source_type": "intent"},
            "panoramic_narrative": {"cn": "一位少女", "en": "a girl"},
            "dimension_narratives": {},
        }
        cleaned, report = engine.sanitize(bp)
        assert cleaned == bp
        assert report["total_actions"] == 0
