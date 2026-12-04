# 参数单与工作流解耦测试套件

## 目录结构

```
param_schema_tests/
├── README.md                           # 本文件
├── test_param_injection.py             # 参数注入测试
├── test_schema_validation.py           # 参数单验证测试
├── test_cloud_vs_comfyui.py           # 云端 vs ComfyUI 参数单对比测试
├── fixtures/                           # 测试数据
│   ├── comfyui_workflow_api.json      # ComfyUI API 格式工作流
│   ├── comfyui_param_schema.json      # ComfyUI 参数单
│   └── cloud_param_schema.json        # 云端参数单
└── mock_server.py                      # 模拟后端服务器（可选）
```

## 测试目标

1. **参数盲投精准性**：验证参数单上的数据能精准无误地投递到工作流中
2. **ComfyUI 参数单**：包含实际 ComfyUI 节点信息（node_id, field, class_type）
3. **云端参数单**：纯语义化参数，无节点信息
4. **双引擎兼容性**：同一套参数单结构支持两种引擎

## 运行测试

```bash
# 运行所有测试
cd D:\L-Port-Comfy\backend
python -m pytest tests/param_schema_tests/ -v

# 运行单个测试
python -m pytest tests/param_schema_tests/test_param_injection.py -v

# 运行带详细输出
python -m pytest tests/param_schema_tests/test_param_injection.py -v -s
```

## 核心验证点

### 1. ComfyUI 参数单必须包含的信息
- `node_id`: 节点 ID（字符串）
- `field`: 字段名（如 "seed", "text", "cfg"）
- `class_type`: 节点类型（如 "KSampler", "CLIPTextEncode"）
- `inject`: 注入坐标数组

### 2. 云端参数单必须包含的信息
- `semantic_role`: 语义角色（如 "prompt", "size", "quality"）
- `api_field`: API 字段名（如 "prompt", "size", "quality"）
- 无需 `node_id` 和 `class_type`

### 3. 参数盲投验证
- 参数值能正确注入到工作流的指定位置
- 类型转换正确（int, float, string, bool）
- 多坐标注入支持（一个参数注入到多个节点）
