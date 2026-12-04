# 插件模板

这是一个完整的插件开发模板，包含了所有必需的组件和最佳实践。

## 使用方法

1. **复制模板**
   ```bash
   cp -r PLUGIN_TEMPLATE your_plugin_name
   cd your_plugin_name
   ```

2. **修改插件信息**
   - 打开 `plugin.py`
   - 修改 `MyInput` 和 `MyOutput` 的字段定义
   - 修改 `metadata` 中的插件信息（name、display_name、author、description、tags）
   - 实现 `execute()` 方法

3. **编写测试**
   - 修改 `test_plugin.py` 中的测试用例
   - 确保覆盖主要功能路径

4. **运行测试**
   ```bash
   pytest test_plugin.py -v
   ```

5. **验证插件**
   ```bash
   python plugin.py
   ```

## 文件说明

- `plugin.py` - 插件主文件，包含完整的插件实现示例
- `test_plugin.py` - 单元测试文件，演示如何测试插件
- `__init__.py` - Python 包标识文件
- `README.md` - 本文档

## 开发注意事项

### 输入 Schema (MyInput)
- 所有字段必须有 `description`（用作前端 label）
- 使用 `portType` 指定端口数据类型
- select 字段用 `options`，不要写 `"type": "select"`
- UI 控件提示用 `format`，不要污染 `type`

### 输出 Schema (MyOutput)
- 所有字段必须有 `portType`（影响端口色标和连线兼容性）
- 输出字段也应该有 `description`

### 参数配置 (get_parameter_config)
- `pinnable` 默认应该是 `True`（允许暴露为端口）
- `default_pinned=True` 只给主输入
- `importance` 范围 1-10，影响 UI 排序

### 执行方法 (execute)
- `inputs` 已经过校验，字段必存在，默认值已填充
- 不要依赖 `context` 中的具体 key，用 `.get()` 并处理 None
- 返回值会被校验，key 和类型必须匹配 output schema
- 业务异常直接抛出，让框架捕获
- 不要静默吞异常

## 参考文档

详细的插件开发规范请参考：`app/plugins/README.md`

## 示例插件

可以参考以下现有插件：
- `builtin_io/text_input/` - 简单的文本输入插件
- `builtin_io/image_input/` - 图片输入插件
- `functional/image_to_prompt/` - 复杂的功能插件，包含 LLM 调用
