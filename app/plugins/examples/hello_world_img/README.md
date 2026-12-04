# Hello World Image 插件

接收一个图片输入，输出固定的图片路径。

## 功能

- **输入**：任意图片路径
- **输出**：固定图片路径（示例路径，需替换为实际路径）

## 使用方法

### 独立运行

```bash
cd app/plugins/examples/hello_world_img
python plugin.py
```

### 在管线中使用

```json
{
  "nodes": [
    {
      "id": "1",
      "type": "hello_world_img",
      "data": {
        "image_path": "任意路径"
      }
    }
  ]
}
```

## 测试

```bash
cd app/plugins/examples/hello_world_img
python plugin.py  # 直接运行验证输出
```
