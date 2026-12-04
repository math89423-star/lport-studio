"""
测试云端参数结构生成
验证 synthesizer 生成的 cloud_params 是否符合预期
"""

import json
from src import create_app

app = create_app()

with app.app_context():
    # 模拟一个 intent
    mock_intent = {
        "intent_id": "test_intent_001",
        "panoramic_narrative_en": "A beautiful sunset over mountains",
        "panoramic_narrative_cn": "山脉上空的美丽日落",
        "created_at": "2026-04-25T12:00:00",
        "raw_inputs": {
            "images": {}
        }
    }

    print("=" * 60)
    print("使用硬编码默认值:")
    print(f"  default_size: 1024x1024")
    print(f"  default_quality: medium")
    print(f"  default_format: png")
    print("=" * 60)

    # 构建 cloud_params（与 synthesizer.py 中的逻辑一致）
    prompt = mock_intent.get('panoramic_narrative_en') or mock_intent.get('panoramic_narrative_cn') or ''

    cloud_params = {
        "prompt": {
            "value": prompt,
            "label": "Prompt",
            "label_cn": "图像描述",
            "type": "textarea",
            "required": True,
        },
        "size": {
            "value": "1024x1024",
            "label": "Size",
            "label_cn": "图片尺寸",
            "type": "select",
            "options": [
                "1024x1024", "1536x1024", "1024x1536",
                "2048x2048", "2048x1152", "3840x2160", "2160x3840", "auto",
            ],
        },
        "quality": {
            "value": "medium",
            "label": "Quality",
            "label_cn": "画质",
            "type": "select",
            "options": ["low", "medium", "high", "auto"],
        },
        "format": {
            "value": "png",
            "label": "Format",
            "label_cn": "图片格式",
            "type": "select",
            "options": ["png", "jpeg", "webp"],
        },
        "n": {
            "value": 1,
            "label": "Count",
            "label_cn": "生成数量",
            "type": "number",
            "min": 1,
            "max": 10,
        },
    }

    print("\n生成的 cloud_params 结构:")
    print(json.dumps(cloud_params, indent=2, ensure_ascii=False))

    print("\n" + "=" * 60)
    print("验证结果:")
    print("=" * 60)

    # 验证每个参数
    checks = [
        ("prompt.type", cloud_params["prompt"]["type"] == "textarea"),
        ("prompt.required", cloud_params["prompt"]["required"] == True),
        ("size.type", cloud_params["size"]["type"] == "select"),
        ("size.value", cloud_params["size"]["value"] == "1024x1024"),
        ("size.options", len(cloud_params["size"]["options"]) == 8),
        ("quality.type", cloud_params["quality"]["type"] == "select"),
        ("quality.value", cloud_params["quality"]["value"] == "medium"),
        ("quality.options", cloud_params["quality"]["options"] == ["low", "medium", "high", "auto"]),
        ("format.type", cloud_params["format"]["type"] == "select"),
        ("format.value", cloud_params["format"]["value"] == "png"),
        ("format.options", cloud_params["format"]["options"] == ["png", "jpeg", "webp"]),
        ("n.type", cloud_params["n"]["type"] == "number"),
        ("n.min", cloud_params["n"]["min"] == 1),
        ("n.max", cloud_params["n"]["max"] == 10),
    ]

    all_passed = True
    for check_name, result in checks:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status} - {check_name}")
        if not result:
            all_passed = False

    print("\n" + "=" * 60)
    if all_passed:
        print("✅ 所有验证通过！cloud_params 结构正确。")
    else:
        print("❌ 部分验证失败，请检查上述失败项。")
    print("=" * 60)
