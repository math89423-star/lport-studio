import pytest
# backend/tests/test_scanner_regression.py

import json
import os

from src.services.workflow.template_scanner import TemplateScanner


def test_real_workflow_scan():
    print("Regression Test: Real Workflow Scan")
    print("=" * 80)

    workflow_path = os.environ.get("LPORT_TEST_WORKFLOW_JSON", "")
    if not workflow_path or not os.path.exists(workflow_path):
        pytest.skip("需要 LPORT_TEST_WORKFLOW_JSON 指向一个 ComfyUI workflow JSON")
    print(f"\nLoading: {workflow_path}")

    with open(workflow_path, 'r', encoding='utf-8') as f:
        workflow_data = json.load(f)

    api_workflow = {}
    for node in workflow_data.get('nodes', []):
        node_id = str(node['id'])
        node_type = node['type']
        inputs = {}

        if 'widgets_values' in node and node_type == 'KSampler':
            if len(node['widgets_values']) >= 6:
                inputs['seed'] = node['widgets_values'][0]
                inputs['steps'] = node['widgets_values'][2]
                inputs['cfg'] = node['widgets_values'][3]

        api_workflow[node_id] = {'class_type': node_type, 'inputs': inputs}

    print(f"Loaded: {len(api_workflow)} nodes")

    scanner = TemplateScanner()
    result = scanner.scan(api_workflow)

    print(f"Result type: {type(result)}")

    if isinstance(result, dict):
        print(f"Result keys: {list(result.keys())}")
        # Scanner 返回的是 suggested_params，不是 exposed_params
        if 'suggested_params' in result:
            ep = result['suggested_params']
            exposed_params = json.loads(ep) if isinstance(ep, str) else ep
        elif 'exposed_params' in result:
            ep = result['exposed_params']
            exposed_params = json.loads(ep) if isinstance(ep, str) else ep
        else:
            print("ERROR: No suggested_params or exposed_params key")
            return False
    elif isinstance(result, str):
        exposed_params = json.loads(result)
    else:
        print(f"ERROR: Unexpected result format")
        return False

    print(f"Parameters: {len(exposed_params)}")

    has_value_type = sum(1 for p in exposed_params if p.get('value_type'))
    print(f"With value_type: {has_value_type}/{len(exposed_params)}")

    for param in exposed_params:
        key = param.get('key', '')
        if 'seed' in key.lower() or 'cfg' in key.lower() or 'steps' in key.lower():
            print(f"  {key}: role={param.get('semantic_role')}, type={param.get('value_type')}")

    success = has_value_type == len(exposed_params)
    print(f"\nResult: {'PASS' if success else 'FAIL'}")
    return success


if __name__ == "__main__":
    success = test_real_workflow_scan()
    sys.exit(0 if success else 1)
