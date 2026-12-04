---
name: lport-model-curation
description: L-Port 模型资产检索、选型与下载流程；区分已缓存资产和公网候选，下载前必须核对文件信息；写操作按当前权限模式执行（审批或直接）。用户要找模型、问当前有哪些模型、比较候选或要求下载/清理模型文件时使用。
whenToUse: 模型库存盘点、HuggingFace/ModelScope 检索、模型下载审批、旧模型/来源不明 LoRA 删除、模型文件路径核对。
---

# L-Port 模型策展

## 激活条件

| IF | THEN |
| --- | --- |
| 用户问当前有哪些模型/某个分类有什么 | 调用 `model_inventory`，再按分类列样例 |
| 用户要找某个模型或候选 | 调用 `model_search`，只给仓库候选，不编造文件 |
| 用户要求下载模型 | 核对直链/分类/文件名/大小/校验，再按当前权限模式提交下载 |
| 用户要求删除模型 | 先调 `model_files` 取精确路径，确认清单后再按当前权限模式删除 |
| 用户要求清理驱动包/下载残留/任意文件，或新建、复制、移动文件 | 按当前权限模式调用 `file_ops`；删除前列清单 |
| 用户要求给模型卡片换封面 | 按当前权限模式调用 `model_cover_set(model_filename, image_path)`，以返回的 `thumbnail_url` 为准 |
| 用户问“这个模型能不能跑 / 选哪个族 / 显存够不够” | 走 `lport-model-routing` 或 `lport-resource-ops` |
| 用户要改提示词格式 | 走 `lport-prompt-bridge` |

## 先看本地库存

1. 先调用 `mcp__lport-steward__model_inventory`，确认目标分类下已有哪些资产，避免重复下载。
2. 用户给出模型名称但不确定仓库时，调用 `mcp__lport-steward__model_search`，`query` 用模型名或风格关键词，`limit` 控制在 8 左右。
3. 向用户展示候选时只给：仓库 ID、下载量/点赞量、文件是否明确、与需求的匹配点。不要编造文件大小或 license。

## 下载前核对

提交写操作前必须确认以下信息：

- URL 是 HuggingFace 或 ModelScope 的 `resolve` / `download` 文件直链，不是仓库首页。
- `category` 是 ComfyUI `models` 下已存在的子目录，例如 `checkpoints`、`loras`、`vae`。
- `filename` 不含路径分隔符，且不会覆盖无关文件。
- 已知文件大小时传 `size_bytes`；有 sha256 时传 `expected_sha256`。
- `reason` 写清楚用途和来源，方便审批人判断。
- 目标模型是否与现有模板 `model_family` / LoRA 族兼容，先看 `workflow_list`；不兼容就不要建议下载后再硬套。
- 显存是否够不由文件大小推断；需要时走 `lport-resource-ops`。

## 提交下载

调用 `mcp__lport-steward__model_download_request`。审批模式下只创建审批；完全模式下工具会直接创建下载作业并落盘。返回后按实际状态向用户报告：

- 审批模式：审批 token、目标分类/路径、大小/校验信息，以及“当前状态 pending，等待你确认；确认前不会落盘”
- 完全模式：job id、目标路径、下载状态；不要说“等待审批”

## 文件管理

用户已授权对 L-Port 托管根（models / instance / uploads / workspace）做文件管理；具体执行方式看当前权限模式：

1. 驱动安装包、浏览器 `.crdownload` 残留、错放的封面图等非模型文件，用 `file_ops(operation="delete", root="models", path="checkpoints/...")`。完全模式立即删除；审批模式先创建审批。两种模式都要先列出精确路径和大小。
2. 新建、复制、移动、写文本用 `file_ops` 的 `mkdir/write/copy/move`；目标已存在时默认不覆盖，除非用户明确说覆盖。
3. 目录删除必须显式 `recursive=true`；禁止删除根目录本身。路径必须以 `models|instance|uploads|workspace` 为根，越界由工具拒绝。
4. 设置模型卡片封面：
   - 图片通常已在 `models/checkpoints/` 下（例如 `Illustrious-XL-v2.0.png`）；
   - 调用 `model_cover_set(model_filename="Illustrious-XL-v2.0.safetensors", image_path="checkpoints/Illustrious-XL-v2.0.png")`；
   - 完全模式直接写入；审批模式先生成审批；
   - 工具返回的 `thumbnail_url` 才是前端 `ModelCard` 读取的地址，不要只把图片 `cp` 到模型目录。
5. 模型权重批量清理仍可走 `model_delete_request`；完全模式下它会直接执行，但仍必须先列完整清单。

## 清理旧模型

用户明确要求删除旧模型或来源不明的 LoRA 时：

1. 先调用 `mcp__lport-steward__model_files`，按 `category` / `query` / `limit` 拉取真实文件清单；必须使用返回的 `path`（形如 `loras/foo.safetensors`），不能凭截图里的文件名猜路径。
2. 向用户列出完整候选清单，至少包含相对路径、大小、修改时间；对“过时/来源不明”的判断只做标注，不替用户做最终决定。
3. 用户确认具体清单后，调用 `mcp__lport-steward__model_delete_request(paths=[...], reason=...)`。审批模式创建审批；完全模式直接执行。一次最多 20 个文件，超过就分批；不要用目录、通配符或 shell `rm`。
4. 审批模式返回 token，并说明“当前状态 pending，批准后才会永久删除，删除不可恢复”；完全模式返回执行结果，只有在工具确认删除后才说已释放空间。

## 输出格式

- 库存：已有资产与分类，先判是否重复。
- 候选：仓库 ID、下载/点赞、文件是否明确、与需求匹配点。
- 写操作：`pending` 审批 / 完全模式已执行；不能混说。
- 风险：大小、校验、license、族兼容、显存未知。

## 示例

```text
[Input]
找 Illustrious 的模型，先看本地有没有，再给候选。

[Output]
库存：checkpoints 下已有 3 个 Illustrious 系资产，不重复下载
候选：repo A（下载量/点赞以 `model_search` 返回为准；文件明确）；repo B（文件不明确，仅作备选）
写操作：未提交；等你选具体 repo/file 后再走 `model_download_request`
风险：文件大小/license 未确认；不凭文件名猜架构或显存
```

## 反模式

| IF | THEN |
| --- | --- |
| 把公网搜索结果说成“已安装” | 判虚假库存 |
| 凭文件名推断架构 / 显存 / LoRA 兼容 | 判编造 |
| 审批被拒绝后重复创建同一审批 | 判不合格 |
| 把图片 `cp` 到模型目录说成封面已绑定 | 判未完成：必须走 `model_cover_set` |
| 下载前不核对直链 / 大小 / 校验 | 判不合格 |

## 禁止

- 禁止用 bash、curl、wget 或 Python 直接下载模型。
- 禁止用 shell `rm` 删除文件；文件操作走 `file_ops`，模型批量清理走 `model_delete_request` 或 `file_ops`。
- 禁止在审批被拒绝后重复创建同一审批或绕过审批。
- 禁止把公网搜索结果说成“已经安装”。
- 禁止凭文件名推断模型架构、显存占用或 LoRA 兼容性。
- 禁止把“图片复制到模型目录”说成“模型卡片封面已绑定”；必须调用 `model_cover_set` 或写 `instance/thumbnails`。
