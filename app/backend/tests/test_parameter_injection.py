# backend/scripts/test_parameter_injection.py
"""
测试 SDXL 工作流参数注入

用法:
    python backend/scripts/test_parameter_injection.py
"""
import os
import sys
import json

# 将 backend 根目录加入系统路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src import create_app
from src.core.extensions import db
from src.models.workflow_template import WorkflowTemplate
from src.services.workflow.template_engine import TemplateEngine

def test_parameter_injection():
    """测试参数注入功能"""
    app = create_app()
    with app.app_context():
        print("🧪 测试 SDXL 工作流参数注入...\n")

        # 查询 T2M 工作流
        t2m = WorkflowTemplate.query.filter_by(name="SDXL 文生图核心流程").first()

        if not t2m:
            print("❌ 未找到 SDXL 文生图核心流程")
            return

        print(f"📋 测试工作流: {t2m.name}")
        print(f"   ID: {t2m.id}")

        # 准备测试参数
        test_params = {
            "seed_1": 12345,
            "steps_1": 30,
            "cfg_1": 7.5,
            "width_23": 1024,
            "height_23": 1024,
            "prompt_20": "a beautiful anime girl, masterpiece, best quality",
            "prompt_22": "lowres, bad anatomy, bad hands"
        }

        print(f"\n📝 测试参数:")
        for key, value in test_params.items():
            print(f"   {key}: {value}")

        try:
            # 使用 TemplateEngine 生成工作流
            print(f"\n🔧 调用 TemplateEngine.generate_workflow...")
            workflow = TemplateEngine.generate_workflow(
                template=t2m,
                params=test_params
            )

            if workflow:
                print(f"✅ 工作流生成成功！")
                print(f"   节点数量: {len(workflow)}")

                # 检查关键节点的参数是否正确注入
                print(f"\n🔍 检查参数注入结果:")

                # 查找 KSampler 节点
                ksampler_found = False
                for node_id, node_data in workflow.items():
                    if node_data.get("class_type") == "KSampler":
                        ksampler_found = True
                        inputs = node_data.get("inputs", {})
                        print(f"\n   [KSampler 节点 {node_id}]")
                        print(f"      seed: {inputs.get('seed', 'N/A')}")
                        print(f"      steps: {inputs.get('steps', 'N/A')}")
                        print(f"      cfg: {inputs.get('cfg', 'N/A')}")
                        break

                if not ksampler_found:
                    print(f"   ⚠️  未找到 KSampler 节点")

                # 查找 CLIPTextEncodeSDXL 节点
                clip_found = False
                for node_id, node_data in workflow.items():
                    if node_data.get("class_type") == "CLIPTextEncodeSDXL":
                        clip_found = True
                        inputs = node_data.get("inputs", {})
                        text_g = str(inputs.get('text_g', 'N/A'))
                        text_l = str(inputs.get('text_l', 'N/A'))
                        print(f"\n   [CLIPTextEncodeSDXL 节点 {node_id}]")
                        print(f"      text_g: {text_g[:50]}...")
                        print(f"      text_l: {text_l[:50]}...")
                        break

                if not clip_found:
                    print(f"   ⚠️  未找到 CLIPTextEncodeSDXL 节点")

                # 查找 EmptyLatentImage 节点
                latent_found = False
                for node_id, node_data in workflow.items():
                    if node_data.get("class_type") == "EmptyLatentImage":
                        latent_found = True
                        inputs = node_data.get("inputs", {})
                        print(f"\n   [EmptyLatentImage 节点 {node_id}]")
                        print(f"      width: {inputs.get('width', 'N/A')}")
                        print(f"      height: {inputs.get('height', 'N/A')}")
                        break

                if not latent_found:
                    print(f"   ⚠️  未找到 EmptyLatentImage 节点")

                print(f"\n✅ 参数注入测试完成！")

            else:
                print(f"❌ 工作流生成失败: workflow 为空")

        except Exception as e:
            print(f"❌ 测试失败: {str(e)}")
            import traceback
            traceback.print_exc()

if __name__ == '__main__':
    test_parameter_injection()
