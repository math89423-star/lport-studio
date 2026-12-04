# Steward Prompt Sources

青汐的提示词正文只维护在本目录。`persona.py`、`chat_service.py`、`dsh_runtime.py` 只负责读取、替换和注入，不再保存提示词正文。

| 文件 | 用途 | 占位符 |
|---|---|---|
| `persona.md` | 身份、外观、性格、称呼与人格边界；注入 DSH `personaPrefix`，legacy 聊天作为末段人格块 | `name`、`latin_name`、`address`、`self_ref`、`language` |
| `system.md` | 工作方式、当前环境、工具边界；写入工作区 `AGENTS.md` 和 legacy system prompt | `MODEL_ROOT`、`CURRENT_TIME` |
| `runtime.md` | DSH 运行时约定；只写入工作区 `AGENTS.md`，不含人格正文 | `MODEL_ROOT` |
| `permissions/direct.md` | 完全模式的执行权限说明 | 无 |
| `permissions/approval.md` | 审批模式的执行权限说明 | 无 |
| `dsh_suffix.md` | DSH `personaSuffix`；`{{cwd}}` 由 DSH 自己插值，加载时保持原样 | `cwd`（DSH 层） |

注册表与加载器：`prompt_loader.py`。缺文件、空文件、缺占位符或残留未解析占位符都会立即抛错，不静默降级。

修改提示词后重启 backend 生效；`tests/test_steward_prompts.py` 校验文件完整性、占位符和人格边界。
