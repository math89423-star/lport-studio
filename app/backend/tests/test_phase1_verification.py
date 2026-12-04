# backend/tests/test_phase1_verification.py
"""
Phase 1 功能验证脚本

验证内容：
1. 数据库表结构正确
2. AssetMetadataRecord 模型正常工作
3. AssetPackResolver 查询功能正常
4. API 端点正常响应

运行方式：
cd backend && python tests/test_phase1_verification.py
"""

import sys
import os

# 设置 UTF-8 编码
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src import create_app
from src.core.extensions import db
from src.models.copilot_models import AssetMetadataRecord, StructuredIntentRecord
from src.services.ai.asset_pack_resolver import AssetPackResolver
import json


def test_database_tables():
    """测试 1: 验证数据库表结构"""
    print("\n" + "="*60)
    print("测试 1: 验证数据库表结构")
    print("="*60)

    app = create_app()
    with app.app_context():
        inspector = db.inspect(db.engine)
        tables = inspector.get_table_names()

        # 检查必需的表
        required_tables = [
            'structured_intent_records',
            'asset_metadata_records',
            'task_logs'
        ]

        for table in required_tables:
            if table in tables:
                print(f"✅ 表 {table} 存在")
            else:
                print(f"❌ 表 {table} 不存在")
                return False

        # 检查 task_logs 的 source_intent_id 字段
        task_log_cols = [col['name'] for col in inspector.get_columns('task_logs')]
        if 'source_intent_id' in task_log_cols:
            print(f"✅ task_logs.source_intent_id 字段存在")
        else:
            print(f"❌ task_logs.source_intent_id 字段不存在")
            return False

        print("\n✅ 数据库表结构验证通过")
        return True


def test_asset_metadata_crud():
    """测试 2: 验证 AssetMetadataRecord CRUD 操作"""
    print("\n" + "="*60)
    print("测试 2: 验证 AssetMetadataRecord CRUD 操作")
    print("="*60)

    app = create_app()
    with app.app_context():
        # 清理测试数据
        AssetMetadataRecord.query.filter_by(filename='test_lora.safetensors').delete()
        db.session.commit()

        # 创建测试资产元数据
        test_metadata = {
            "schema_version": "v1.1",
            "asset_type": "lora",
            "filename": "test_lora.safetensors",
            "display_name": "测试 LoRA",
            "architecture_family": "sdxl",
            "compatible_with": ["sdxl", "pony"],
            "semantic_role": "character",
            "primary_trigger": "test_character",
            "alternative_triggers": ["test", "character"],
            "trigger_mode": "explicit",
        }

        # 创建记录
        record = AssetMetadataRecord.from_metadata(
            asset_type="lora",
            filename="test_lora.safetensors",
            metadata_dict=test_metadata
        )
        db.session.add(record)
        db.session.commit()
        print(f"✅ 创建资产元数据: {record.filename}")

        # 读取记录
        fetched = AssetMetadataRecord.query.filter_by(filename='test_lora.safetensors').first()
        if fetched:
            print(f"✅ 读取资产元数据: {fetched.filename}")
            print(f"   - asset_type: {fetched.asset_type}")
            print(f"   - architecture_family: {fetched.architecture_family}")
            print(f"   - semantic_role: {fetched.semantic_role}")
        else:
            print(f"❌ 读取资产元数据失败")
            return False

        # 更新记录
        fetched.user_rating = 5
        fetched.usage_count = 10
        db.session.commit()
        print(f"✅ 更新资产元数据: rating={fetched.user_rating}, usage_count={fetched.usage_count}")

        # 删除记录
        db.session.delete(fetched)
        db.session.commit()
        print(f"✅ 删除资产元数据")

        print("\n✅ AssetMetadataRecord CRUD 操作验证通过")
        return True


def test_asset_pack_resolver():
    """测试 3: 验证 AssetPackResolver 查询功能"""
    print("\n" + "="*60)
    print("测试 3: 验证 AssetPackResolver 查询功能")
    print("="*60)

    app = create_app()
    with app.app_context():
        # 创建测试数据
        test_assets = [
            {
                "asset_type": "checkpoint",
                "filename": "animagineXL_v31.safetensors",
                "metadata": {
                    "schema_version": "v1.1",
                    "display_name": "Animagine XL v3.1",
                    "architecture_family": "sdxl",
                }
            },
            {
                "asset_type": "lora",
                "filename": "raiden_shogun_v2.safetensors",
                "metadata": {
                    "schema_version": "v1.1",
                    "display_name": "雷电将军 v2",
                    "architecture_family": "sdxl",
                    "semantic_role": "character",
                    "trigger_mode": "none",
                }
            },
            {
                "asset_type": "lora",
                "filename": "impasto_style.safetensors",
                "metadata": {
                    "schema_version": "v1.1",
                    "display_name": "厚涂风格",
                    "architecture_family": "sdxl",
                    "semantic_role": "style",
                    "trigger_mode": "none",
                }
            }
        ]

        # 清理并创建测试数据
        for asset in test_assets:
            AssetMetadataRecord.query.filter_by(filename=asset['filename']).delete()
        db.session.commit()

        for asset in test_assets:
            record = AssetMetadataRecord.from_metadata(
                asset_type=asset['asset_type'],
                filename=asset['filename'],
                metadata_dict=asset['metadata']
            )
            db.session.add(record)
        db.session.commit()
        print(f"✅ 创建 {len(test_assets)} 个测试资产")

        # 测试 get_by_filename
        result = AssetPackResolver.get_by_filename('raiden_shogun_v2.safetensors')
        if result and result['filename'] == 'raiden_shogun_v2.safetensors':
            print(f"✅ get_by_filename 测试通过")
        else:
            print(f"❌ get_by_filename 测试失败")
            return False

        # 测试 get_by_role
        characters = AssetPackResolver.get_by_role('character', 'sdxl')
        if len(characters) >= 1:
            print(f"✅ get_by_role 测试通过: 找到 {len(characters)} 个角色 LoRA")
        else:
            print(f"❌ get_by_role 测试失败")
            return False

        # 测试 get_by_architecture
        sdxl_assets = AssetPackResolver.get_by_architecture('sdxl')
        if len(sdxl_assets) >= 3:
            print(f"✅ get_by_architecture 测试通过: 找到 {len(sdxl_assets)} 个 SDXL 资产")
        else:
            print(f"❌ get_by_architecture 测试失败")
            return False

        # 测试 resolve_asset_pack
        asset_pack = AssetPackResolver.resolve_asset_pack(
            base_model='animagineXL_v31.safetensors',
            character_loras=['raiden_shogun_v2.safetensors'],
            style_loras=['impasto_style.safetensors']
        )

        if (asset_pack['base_model'] and
            len(asset_pack['character_loras']) == 1 and
            len(asset_pack['style_loras']) == 1):
            print(f"✅ resolve_asset_pack 测试通过")
            print(f"   - base_model: {asset_pack['base_model']['filename']}")
            print(f"   - character_loras: {len(asset_pack['character_loras'])} 个")
            print(f"   - style_loras: {len(asset_pack['style_loras'])} 个")
        else:
            print(f"❌ resolve_asset_pack 测试失败")
            return False

        # 清理测试数据
        for asset in test_assets:
            AssetMetadataRecord.query.filter_by(filename=asset['filename']).delete()
        db.session.commit()

        print("\n✅ AssetPackResolver 查询功能验证通过")
        return True


def test_api_endpoints():
    """测试 4: 验证 API 端点"""
    print("\n" + "="*60)
    print("测试 4: 验证 API 端点")
    print("="*60)

    app = create_app()
    client = app.test_client()

    with app.app_context():
        # 清理测试数据
        AssetMetadataRecord.query.filter_by(filename='api_test_lora.safetensors').delete()
        db.session.commit()

    # 测试 POST 创建资产元数据
    response = client.post('/api/assets/metadata', json={
        'asset_type': 'lora',
        'filename': 'api_test_lora.safetensors',
        'metadata': {
            'schema_version': 'v1.0',
            'display_name': 'API 测试 LoRA',
            'architecture': {'family': 'sdxl'},
            'semantic': {'role': 'style'}
        }
    })

    if response.status_code == 200:
        print(f"✅ POST /api/assets/metadata 测试通过")
    else:
        print(f"❌ POST /api/assets/metadata 测试失败: {response.status_code}")
        return False

    # 测试 GET 获取资产元数据
    response = client.get('/api/assets/metadata/api_test_lora.safetensors')
    if response.status_code == 200:
        data = response.get_json()
        if data['success'] and data['data']['filename'] == 'api_test_lora.safetensors':
            print(f"✅ GET /api/assets/metadata/<filename> 测试通过")
        else:
            print(f"❌ GET /api/assets/metadata/<filename> 数据不正确")
            return False
    else:
        print(f"❌ GET /api/assets/metadata/<filename> 测试失败: {response.status_code}")
        return False

    # 测试 GET 获取所有资产元数据
    response = client.get('/api/assets/metadata')
    if response.status_code == 200:
        data = response.get_json()
        if data['success']:
            print(f"✅ GET /api/assets/metadata 测试通过: 找到 {data['total']} 个资产")
        else:
            print(f"❌ GET /api/assets/metadata 数据不正确")
            return False
    else:
        print(f"❌ GET /api/assets/metadata 测试失败: {response.status_code}")
        return False

    # 测试 DELETE 删除资产元数据
    response = client.delete('/api/assets/metadata/api_test_lora.safetensors')
    if response.status_code == 200:
        print(f"✅ DELETE /api/assets/metadata/<filename> 测试通过")
    else:
        print(f"❌ DELETE /api/assets/metadata/<filename> 测试失败: {response.status_code}")
        return False

    print("\n✅ API 端点验证通过")
    return True


def main():
    """运行所有测试"""
    print("\n" + "="*60)
    print("Phase 1 功能验证开始")
    print("="*60)

    tests = [
        ("数据库表结构", test_database_tables),
        ("AssetMetadataRecord CRUD", test_asset_metadata_crud),
        ("AssetPackResolver 查询", test_asset_pack_resolver),
        ("API 端点", test_api_endpoints)
    ]

    results = []
    for name, test_func in tests:
        try:
            result = test_func()
            results.append((name, result))
        except Exception as e:
            print(f"\n❌ 测试 {name} 出现异常: {str(e)}")
            import traceback
            traceback.print_exc()
            results.append((name, False))

    # 打印总结
    print("\n" + "="*60)
    print("Phase 1 功能验证总结")
    print("="*60)

    for name, result in results:
        status = "✅ 通过" if result else "❌ 失败"
        print(f"{status} - {name}")

    all_passed = all(result for _, result in results)

    if all_passed:
        print("\n🎉 Phase 1 所有功能验证通过！")
        print("\n你现在可以：")
        print("1. 在前端资产页面看到资产列表")
        print("2. 为每个 LoRA 填写描述信息（角色/风格/触发词）")
        print("3. 系统能够感知你的资产并为 Phase 2 做好准备")
        return 0
    else:
        print("\n❌ Phase 1 部分功能验证失败，请检查上述错误")
        return 1


if __name__ == '__main__':
    sys.exit(main())
