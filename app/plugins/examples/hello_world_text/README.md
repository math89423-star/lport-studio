# Hello World Text 插件

接收一个输入文本，输出固定的 "hello world" 字符串。

## 功能

- **输入**：任意文本
- **输出**：固定字符串 "hello world"

## 使用方法

### 独立运行

```bash
cd app/plugins/examples/hello_world_text
python plugin.py
```

### 在管线中使用

```json
{
  "nodes": [
    {
      "id": "1",
      "type": "hello_world_text",
      "data": {
        "text": "任意输入"
      }
    }
  ]
}
```

## 测试

```bash
cd app/plugins/examples/hello_world_text
python plugin.py  # 直接运行验证输出
```
