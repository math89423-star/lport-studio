# sdxl_assets/glossary_etl — L-Port 自研 build-time SDXL Glossary ETL
#
# 三层红线:
#   1. 不使用外部仓库 (danbooru-tag-pipeline / DanbooruSearchOnline) 源码
#   2. 不直接并入外部数据 (tags_enhanced.csv / cooccurrence_clean.parquet 等)
#   3. LLM 生成字段永远 candidate，不得写 curated/source=danbooru/renderer_allowed
#
# 目录:
#   contracts/   — JSON Schema 合同 (Phase 0)
#   sources/     — Danbooru API 客户端 (第一方抓取)
#   normalize/   — canonical/deprecated/wiki 确定性处理
#   classify/    — taxonomy 映射 + implication walker + kNN + LLM tiebreaker
#   translate/   — 中文候选生成 (种子导入 + LLM 候选 + alias linter)
#   safety/      — 安全四字段映射
#   reconcile/   — 三方对账引擎 (五路分流)
#   retrieval/   — 四视图索引 + PMI 共现 + 精确匹配
#   reports/     — 构建报告 / 法务边界报告 / 审计包
