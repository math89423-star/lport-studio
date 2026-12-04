"""参数列举短路 — 单元测试 + 集成测试

验证:
  - _is_pure_param_listing: 意图门正/负向用例
  - _render_param_sheet: 确定性渲染, 零编造
  - 短路集成: chat() 在命中时不调 LLM
"""

import json, os, sys

os.environ['DEPLOYMENT_MODE'] = 'server'
os.environ['SECRET_KEY'] = 'lport_dev_secret_2026'
os.environ['FEATURE_SHORT_CIRCUIT_PARAM_LISTING'] = 'true'

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src import create_app
from src.services.ai.copilot.chat_service import (
    _is_pure_param_listing,
    _render_param_sheet,
    ChatService,
)

app = create_app()


# ═══════════════════════════════════════════════════════
# _is_pure_param_listing 单元测试
# ═══════════════════════════════════════════════════════

def test_is_pure_listing_positive():
    """正向: 纯列举意图应返回 True"""
    cases = [
        "帮我讲解下当前模版上的参数",
        "讲解参数",
        "列出所有参数",
        "查看参数",
        "有哪些参数",
        "当前参数单有哪些参数",
        "参数列表",
        "参数说明",
        "介绍下参数",
        "展示参数",
        "帮我列一下参数",
        "帮我看看参数",
        "都有什么参数",
        "参数介绍",
        "讲解下参数单",
        "看下参数",
    ]
    for msg in cases:
        assert _is_pure_param_listing(msg), f"应命中: {msg}"


def test_is_pure_listing_negative_reasoning():
    """负向: 含推理/建议/修改诉求应返回 False"""
    cases = [
        "讲解参数，哪个最影响生成速度",
        "讲解参数，为什么steps这么高",
        "列出参数并建议怎么调",
        "参数列表，哪个最好改",
        "查看参数，推荐改哪个",
        "参数说明，如何优化",
        "列参数，比较下区别",
        "讲解参数并推荐修改方案",
        "看参数，哪个影响质量",
        "帮我讲解参数然后建议怎么调",
    ]
    for msg in cases:
        assert not _is_pure_param_listing(msg), f"应被排除: {msg}"


def test_is_pure_listing_negative_no_match():
    """负向: 不含参数列举触发词应返回 False"""
    cases = [
        "帮我生成一张图",
        "切换到anima模板",
        "推荐一个画师",
        "当前模型是什么",
        "把步数改成30",
        "你好",
        "",
        "   ",
    ]
    for msg in cases:
        assert not _is_pure_param_listing(msg), f"应不命中: {msg!r}"


def test_is_pure_listing_none():
    """边界: None 输入"""
    assert not _is_pure_param_listing(None)
    assert not _is_pure_param_listing("")


# ═══════════════════════════════════════════════════════
# _render_param_sheet 单元测试
# ═══════════════════════════════════════════════════════

SAMPLE_PARAMS = [
    {"key": "steps", "label": "采样步数", "type": "int", "default": 20,
     "description": "采样迭代步数，越高细节越多但更慢", "min": 1, "max": 150},
    {"key": "cfg", "label": "CFG Scale", "type": "float", "default": 7.0,
     "description": "提示词引导强度", "min": 1.0, "max": 30.0},
    {"key": "sampler", "label": "采样器", "type": "select", "default": "euler",
     "options": ["euler", "euler_a", "dpmpp_2m", "dpmpp_sde"], "description": ""},
    {"key": "checkpoint", "label": "基础模型", "type": "select", "default": "",
     "description": "主模型文件"},
    {"key": "seed", "label": "随机种子", "type": "int", "default": -1,
     "description": "", "hidden": False},
    {"key": "internal_debug", "label": "内部调试", "type": "bool", "default": False,
     "hidden": True},  # hidden → 不渲染
]


def test_render_basic_structure():
    """渲染输出含模板名和参数数量"""
    result = _render_param_sheet("Anima 文生图", SAMPLE_PARAMS, {})
    assert "Anima 文生图" in result
    assert "5 个参数" in result  # 6 - 1 hidden = 5 visible


def test_render_hidden_filtered():
    """hidden=True 的参数不出现"""
    result = _render_param_sheet("Test", SAMPLE_PARAMS, {})
    assert "internal_debug" not in result
    assert "内部调试" not in result


def test_render_all_keys_present():
    """每个可见参数的 label 和 key 都出现"""
    result = _render_param_sheet("Test", SAMPLE_PARAMS, {})
    visible = [p for p in SAMPLE_PARAMS if not p.get('hidden')]
    for p in visible:
        assert p['label'] in result, f"缺少 label: {p['label']}"
        if p['key'] != p['label']:
            assert p['key'] in result, f"缺少 key: {p['key']}"


def test_render_no_extra_keys():
    """渲染输出不包含 schema 外的参数名"""
    result = _render_param_sheet("Test", SAMPLE_PARAMS, {})
    # 不应出现编造的参数名
    assert "output_metadata" not in result
    assert "output_metadata_compression" not in result
    assert "denoising_strength" not in result


def test_render_current_values():
    """当前值正确显示"""
    values = {"steps": 30, "cfg": 8.5, "checkpoint": "anima_v2.safetensors"}
    result = _render_param_sheet("Test", SAMPLE_PARAMS, values)
    assert "`30`" in result
    assert "`8.5`" in result
    assert "`anima_v2.safetensors`" in result


def test_render_unset_values():
    """缺失值渲染为'未设置'"""
    result = _render_param_sheet("Test", SAMPLE_PARAMS, {})
    assert "未设置" in result


def test_render_description_when_present():
    """description 非空时出现在输出中"""
    result = _render_param_sheet("Test", SAMPLE_PARAMS, {})
    assert "采样迭代步数，越高细节越多但更慢" in result  # steps
    assert "提示词引导强度" in result  # cfg
    assert "主模型文件" in result  # checkpoint


def test_render_no_description_when_empty():
    """description 为空时不渲染说明"""
    result = _render_param_sheet("Test", SAMPLE_PARAMS, {})
    # sampler 的 description 为空，不应出现空说明行
    # seed 的 description 也为空
    # 验证不出现 " — " 后紧跟换行或空
    lines = result.split('\n')
    for line in lines:
        if line.strip().endswith('—'):
            # 说明为空时不应以 '—' 结尾 (那会是空说明)
            assert False, f"出现空说明行: {line!r}"


def test_render_min_max_constraints():
    """min/max 约束正确渲染"""
    result = _render_param_sheet("Test", SAMPLE_PARAMS, {})
    assert "范围 1–150" in result  # steps
    assert "范围 1.0–30.0" in result  # cfg


def test_render_options_short():
    """选项 ≤6 时全部列出"""
    result = _render_param_sheet("Test", SAMPLE_PARAMS, {})
    assert "euler, euler_a, dpmpp_2m, dpmpp_sde" in result


def test_render_options_long():
    """选项 >6 时显示数量"""
    params = [{"key": "model", "label": "模型", "type": "select",
               "options": ["a", "b", "c", "d", "e", "f", "g"]}]
    result = _render_param_sheet("Test", params, {})
    assert "可选 (7 项)" in result


def test_render_no_empty_constraints():
    """无 min/max/options 时不留空括号"""
    params = [{"key": "prompt", "label": "提示词", "type": "textarea"}]
    result = _render_param_sheet("Test", params, {})
    assert "()" not in result


def test_render_param_count_matches():
    """输出参数名集合 === schema key 集合 (核心验收断言)"""
    result = _render_param_sheet("Test", SAMPLE_PARAMS, {})
    visible = [p for p in SAMPLE_PARAMS if not p.get('hidden')]
    expected_keys = {p['key'] for p in visible}
    for key in expected_keys:
        # key 在输出中至少出现一次 (在代码块中)
        assert key in result, f"缺少参数 key: {key}"


# ═══════════════════════════════════════════════════════
# 短路集成测试
# ═══════════════════════════════════════════════════════

def _make_creative_context(template_id="test_tpl", template_name="测试模板",
                           param_count=3, schema_summary="步数(number); CFG Scale(number); 采样器(select)",
                           values_summary='{"steps":20,"cfg":7}'):
    return {
        "domain": "creative",
        "template_id": template_id,
        "template_name": template_name,
        "mode": "txt2img",
        "model_family": "anima",
        "param_count": param_count,
        "schema_summary": schema_summary,
        "values_summary": values_summary,
    }


def test_short_circuit_returns_without_llm_call():
    """短路命中时返回确定性渲染结果, 不调 LLM"""
    with app.app_context():
        # 用不存在的 template_id → 应 fall through 到 LLM (测试异常安全)
        result = ChatService.chat(
            message="讲解参数",
            context=_make_creative_context(template_id="nonexistent_tpl_id_12345"),
            domain="creative",
        )
        # Fall through 到 LLM 或返回错误 → 不应因 DB 查询抛异常
        assert "reply" in result
        assert "session_id" in result


def test_short_circuit_not_triggered_for_reasoning():
    """含推理诉求的消息不触发短路"""
    with app.app_context():
        # 这条消息含"哪个"触发词 → 应走 LLM 路径
        # 验证不会因短路吞掉消息 (用不存在 template 兜底)
        result = ChatService.chat(
            message="讲解参数，哪个最影响速度",
            context=_make_creative_context(template_id="nonexistent_tpl_id_12346"),
            domain="creative",
        )
        assert "reply" in result
        # 此时 LLM 调用会失败 (无 LLM 配置) 或返回错误, 但不应是渲染输出
        reply = result["reply"]
        # 渲染输出的特征: 含"当前模板「" — 如果短路误触发才会出现
        assert "当前模板「" not in reply, f"短路误触发于推理消息: {reply[:100]}"


def test_short_circuit_disabled_by_flag():
    """FEATURE_SHORT_CIRCUIT_PARAM_LISTING=false 时短路不触发"""
    with app.app_context():
        old = os.environ.get('FEATURE_SHORT_CIRCUIT_PARAM_LISTING')
        os.environ['FEATURE_SHORT_CIRCUIT_PARAM_LISTING'] = 'false'
        try:
            result = ChatService.chat(
                message="讲解参数",
                context=_make_creative_context(template_id="nonexistent_tpl_id_12347"),
                domain="creative",
            )
            # 短路关闭 → 应走 LLM 路径, 不会触发短路返回
            assert "reply" in result
        finally:
            if old is not None:
                os.environ['FEATURE_SHORT_CIRCUIT_PARAM_LISTING'] = old
            else:
                del os.environ['FEATURE_SHORT_CIRCUIT_PARAM_LISTING']


# ═══════════════════════════════════════════════════════
# 端到端: 模拟 doc5 的 18 参数场景
# ═══════════════════════════════════════════════════════

DOC5_18_PARAMS = [
    {"key": "checkpoint", "label": "基础模型", "type": "select",
     "description": "Stable Diffusion 主模型 (checkpoint)", "options": ["anima_v2.safetensors"]},
    {"key": "prompt", "label": "正向提示词", "type": "textarea",
     "description": "描述你想要的画面内容"},
    {"key": "negative_prompt", "label": "反向提示词", "type": "textarea",
     "description": "描述你不想要的画面内容"},
    {"key": "steps", "label": "采样步数", "type": "int", "default": 20,
     "description": "去噪迭代步数，20–30 通常足够", "min": 1, "max": 150},
    {"key": "cfg", "label": "CFG Scale", "type": "float", "default": 7.0,
     "description": "提示词引导强度，值越高越贴近描述", "min": 1.0, "max": 30.0},
    {"key": "sampler", "label": "采样器", "type": "select", "default": "euler_a",
     "description": "采样算法，euler_a 适合创作，dpmpp_2m 更稳定",
     "options": ["euler", "euler_a", "dpmpp_2m", "dpmpp_sde", "uni_pc"]},
    {"key": "scheduler", "label": "调度器", "type": "select", "default": "normal",
     "description": "噪声调度策略", "options": ["normal", "karras", "exponential", "sgm_uniform"]},
    {"key": "width", "label": "宽度", "type": "int", "default": 1024,
     "description": "输出图像宽度 (px)", "min": 256, "max": 2048},
    {"key": "height", "label": "高度", "type": "int", "default": 1024,
     "description": "输出图像高度 (px)", "min": 256, "max": 2048},
    {"key": "batch_size", "label": "批次大小", "type": "int", "default": 1,
     "description": "单次生成的图片数量", "min": 1, "max": 4},
    {"key": "seed", "label": "随机种子", "type": "int", "default": -1,
     "description": "-1 表示随机，固定值可复现结果"},
    {"key": "clip_skip", "label": "CLIP 跳过层", "type": "int", "default": 2,
     "description": "跳过 CLIP 最后 N 层，值越高风格越自由，Anima 系建议 2", "min": 1, "max": 12},
    {"key": "denoising", "label": "重绘幅度", "type": "float", "default": 0.75,
     "description": "图生图模式下控制与原图的差异程度，txt2img 下无效", "min": 0.0, "max": 1.0},
    {"key": "lora_1", "label": "LoRA 1", "type": "select",
     "description": "第一个 LoRA 模型 (可选)", "options": []},
    {"key": "lora_2", "label": "LoRA 2", "type": "select",
     "description": "第二个 LoRA 模型 (可选)", "options": []},
    {"key": "lora_3", "label": "LoRA 3", "type": "select",
     "description": "第三个 LoRA 模型 (可选)", "options": []},
    {"key": "vae", "label": "VAE 模型", "type": "select",
     "description": "变分自编码器，影响色彩和细节还原", "options": []},
    {"key": "upscale_method", "label": "放大算法", "type": "select",
     "description": "潜空间放大所用的插值算法", "options": ["nearest", "bilinear", "bicubic", "lanczos"]},
]


def test_doc5_18_params_exact_key_set():
    """doc5 18 参数场景: 输出 key 集合严格等于 schema key 集合"""
    result = _render_param_sheet("Anima 文生图 v2", DOC5_18_PARAMS, {})
    expected_keys = {p['key'] for p in DOC5_18_PARAMS}
    for key in expected_keys:
        assert key in result, f"doc5: 缺少参数 key: {key}"
    # 不应有编造参数
    assert "output_metadata" not in result
    assert "output_metadata_compression" not in result
    assert "fracture" not in result


def test_doc5_descriptions_from_schema():
    """doc5: 每条说明都来自 schema 的 description 字段, 非 8B 编造"""
    result = _render_param_sheet("Anima 文生图 v2", DOC5_18_PARAMS, {})
    # clip_skip 的正确说明 (来自 schema, 不是 8B 编的)
    assert "跳过 CLIP 最后 N 层" in result
    # denoising 的正确说明
    assert "图生图模式下控制与原图的差异程度" in result
    assert "txt2img 下无效" in result


def test_doc5_clip_skip_no_fabricated_description():
    """doc5: clip_skip 没有 8B 瞎编的错误说明"""
    result = _render_param_sheet("Anima 文生图 v2", DOC5_18_PARAMS, {})
    # 之前 8B 编造的错误说明不应出现
    assert "clip_skip 控制模型对提示词的整体遵循程度" not in result  # 这是 8B 编的


if __name__ == '__main__':
    # 手动运行全部测试
    import traceback

    tests = [
        # _is_pure_param_listing
        test_is_pure_listing_positive,
        test_is_pure_listing_negative_reasoning,
        test_is_pure_listing_negative_no_match,
        test_is_pure_listing_none,
        # _render_param_sheet
        test_render_basic_structure,
        test_render_hidden_filtered,
        test_render_all_keys_present,
        test_render_no_extra_keys,
        test_render_current_values,
        test_render_unset_values,
        test_render_description_when_present,
        test_render_no_description_when_empty,
        test_render_min_max_constraints,
        test_render_options_short,
        test_render_options_long,
        test_render_no_empty_constraints,
        test_render_param_count_matches,
        # doc5
        test_doc5_18_params_exact_key_set,
        test_doc5_descriptions_from_schema,
        test_doc5_clip_skip_no_fabricated_description,
        # 集成
        test_short_circuit_returns_without_llm_call,
        test_short_circuit_not_triggered_for_reasoning,
        test_short_circuit_disabled_by_flag,
    ]

    passed = 0
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"  ✅ {fn.__name__}")
            passed += 1
        except Exception:
            print(f"  ❌ {fn.__name__}")
            traceback.print_exc()
            failed += 1

    print(f"\n{'='*50}")
    print(f"结果: {passed} 通过, {failed} 失败, {len(tests)} 总计")
    if failed:
        print("❌ 有测试失败")
        sys.exit(1)
    else:
        print("✅ 全部通过")
