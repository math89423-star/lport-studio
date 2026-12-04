# DanbooruSearchOnline 外部标签检索插件

L-Port 适配器插件 — 将 SuzumiyaAkizuki/DanbooruSearchOnline 包装为 L-Port 标准可编排节点。

## 设计原则

- **外部数据不进 L-Port 词库**: 所有候选标签 `origin="external_plugin"`，不写 `lport_curated`
- **候选池不是最终真值**: 外部库结果只是候选池，必须经 L-Port linter/renderer 二次判定
- **可替换**: 只要输出符合 `CandidateTagSet` 契约，下游不感知具体库来源
- **不捆绑发行**: `distribution.bundle_in_release=false`，仅 dev demo

## 提供的插件节点

| 节点 | 传输 | 说明 |
|------|------|------|
| `danbooru_search_rest` | REST | 通过 `POST /api/search` 调用外部服务 |
| `danbooru_search_mcp` | MCP | 通过 MCP Streamable HTTP 调用 `search_tags` 工具 |

## 输入契约 (TagSearchRequest)

```
query           — 自然语言查询 (中文推荐)
search_mode     — scene/explore/describe/precise
category_filter — all/general/character/copyright
top_k           — 每个分词召回量
limit           — 返回总数上限
popularity_weight — 热度权重
show_nsfw       — 保留字段，公开版固定关闭
```

## 输出契约 (CandidateTagSet)

```
status          — ok/timeout/error/unavailable
tags_string     — 逗号分隔标签 (可直接用于 prompt)
candidates_json — 完整候选列表 JSON
candidate_count — 候选数量
latency_ms      — 调用延迟
provenance_note — 数据溯源 (provider + third_party_data)
```

## 安全规则

1. 所有候选 `origin="external_plugin"`
2. risk_flags 标记 NSFW/暴力/政治风险
3. `show_nsfw=false` 时过滤 nsfw 标签
4. 不得绕过 L-Port linter/renderer

## 环境变量

```
DANBOORU_SEARCH_BASE_URL  — REST API 地址 (默认 http://127.0.0.1:11111)
DANBOORU_MCP_URL          — MCP 端点 (默认 HF Space)
DANBOORU_SEARCH_TIMEOUT   — 超时秒数 (默认 30)
```

## 本地开发

```bash
# 启动外部服务 (需先 clone DanbooruSearchOnline)
cd /path/to/DanbooruSearchOnline
python ui_nicegui.py      # 启动在 127.0.0.1:11111

# 测试 REST 适配器
python -m pytest app/plugins/external/danbooru_search_online/tests/ -v

# 测试 MCP 适配器 (需 HF Space 可访问)
DANBOORU_MCP_URL=https://sakizuki-danboorusearch.hf.space/mcp/mcp \
python -m pytest app/plugins/external/danbooru_search_online/tests/test_mcp_contract.py -v
```
