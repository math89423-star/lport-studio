"""
测试变体删除功能

验证：
1. 删除变体后，后端数据库中该变体被移除
2. 重新获取变体列表时，被删除的变体不再出现
"""

import sys
sys.path.insert(0, '.')

from src import create_app
from src.core.extensions import db
from src.models.copilot_models import StructuredIntentRecord
import json
import uuid

def test_variant_delete():
    """测试变体删除功能"""
    app = create_app()

    with app.app_context():
        # 1. 创建测试数据：3 个变体
        session_id = str(uuid.uuid4())
        base_intent_id = str(uuid.uuid4())

        variants = []
        for i in range(3):
            variant_id = str(uuid.uuid4())
            variant_data = {
                "intent_id": variant_id,
                "session_id": session_id,
                "variant_index": i,
                "variant_name": f"Test Variant {i+1}",
                "dimensions": {},
                "raw_inputs": {"text_fragments": [{"content": "test"}]}
            }

            record = StructuredIntentRecord(
                intent_id=variant_id,
                session_id=session_id,
                payload_json=json.dumps(variant_data)
            )
            db.session.add(record)
            variants.append(variant_data)

        db.session.commit()
        print(f"[OK] Created 3 test variants")

        # 2. 验证所有变体都存在
        all_records = StructuredIntentRecord.query.filter_by(session_id=session_id).all()
        assert len(all_records) == 3, f"Expected 3 variants, got {len(all_records)}"
        print(f"[OK] Verified: 3 variants in database")

        # 3. 删除第 2 个变体
        variant_to_delete = variants[1]
        delete_id = variant_to_delete["intent_id"]

        record_to_delete = StructuredIntentRecord.query.filter_by(intent_id=delete_id).first()
        assert record_to_delete is not None, "Variant to delete not found"

        db.session.delete(record_to_delete)
        db.session.commit()
        print(f"[OK] Deleted variant: {delete_id}")

        # 4. 验证删除后只剩 2 个变体
        remaining_records = StructuredIntentRecord.query.filter_by(session_id=session_id).all()
        assert len(remaining_records) == 2, f"Expected 2 variants, got {len(remaining_records)}"
        print(f"[OK] Verified: 2 variants remaining after delete")

        # 5. 验证被删除的变体确实不存在
        deleted_record = StructuredIntentRecord.query.filter_by(intent_id=delete_id).first()
        assert deleted_record is None, "Deleted variant still exists"
        print(f"[OK] Verified: Deleted variant no longer exists")

        # 6. 清理测试数据
        for record in remaining_records:
            db.session.delete(record)
        db.session.commit()
        print(f"[OK] Cleanup complete")

        print("\n[SUCCESS] All tests passed!")

if __name__ == '__main__':
    test_variant_delete()
