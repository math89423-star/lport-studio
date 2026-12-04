#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""重新扫描模板参数并更新拓扑排序"""

from app import create_app
from src.models.workflow_template import WorkflowTemplate
from src.services.workflow.template_scanner import TemplateScanner
import json
import urllib.request

app = create_app()

with app.app_context():
    # 获取模板
    template = WorkflowTemplate.query.filter_by(name='SDXL 文生图核心流程').first()
    if not template:
        print('❌ 模板未找到')
        exit(1)

    print(f'✅ 找到模板: {template.name}')

    # 加载工作流
    workflow_data = json.loads(template.base_workflow)

    # 判断格式并提取 API 工作流
    if isinstance(workflow_data, dict):
        top_keys = list(workflow_data.keys())[:5]
        if any(k.isdigit() for k in top_keys):
            # 直接是 API 格式
            workflow = workflow_data
            print('📦 检测到直接 API 格式工作流')
            is_wrapped = False
        elif 'api_format' in workflow_data:
            # 包装格式
            workflow = workflow_data['api_format']
            print('📦 检测到包装格式工作流')
            is_wrapped = True
        else:
            print('❌ 无法识别的工作流格式')
            exit(1)

    print(f'   节点数: {len(workflow)}')

    # 获取 object_info
    object_info = None
    try:
        req = urllib.request.Request("http://localhost:8188/object_info")
        with urllib.request.urlopen(req, timeout=5) as resp:
            object_info = json.loads(resp.read())
        print('✅ 成功获取 object_info')
    except Exception as e:
        print(f'⚠️ 无法获取 object_info: {e}')
        print('   将使用回退模式扫描')

    # 重新扫描参数
    print('🔍 重新扫描模板参数...')
    scan_result = TemplateScanner.scan(workflow, {}, object_info)

    # 计算拓扑排序
    print('🔄 计算拓扑排序...')
    topological_order = TemplateScanner.topological_sort(workflow)
    print(f'   拓扑顺序: {topological_order}')

    # 更新 exposed_params
    new_params = json.dumps(scan_result['suggested_params'], ensure_ascii=False)
    template.exposed_params = new_params

    # 更新 base_workflow，添加拓扑排序
    if is_wrapped:
        # 已经是包装格式，直接添加
        workflow_data['topological_order'] = topological_order
    else:
        # 转换为包装格式
        workflow_data = {
            "api_format": workflow,
            "frontend_format": None,
            "topological_order": topological_order
        }

    template.base_workflow = json.dumps(workflow_data, ensure_ascii=False)

    # 提交更新
    from app import db
    db.session.commit()

    print(f'\n✅ 更新成功')
    print(f'   - 参数数量: {len(scan_result["suggested_params"])}')
    print(f'   - 拓扑排序: {topological_order}')

    print('\n前 10 个参数:')
    for i, p in enumerate(scan_result['suggested_params'][:10], 1):
        print(f'  {i}. {p["label"]} (group: {p.get("group")}, order: {p.get("display_order")})')
