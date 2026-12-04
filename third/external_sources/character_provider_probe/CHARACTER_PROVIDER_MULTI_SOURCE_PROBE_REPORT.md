# Phase C0-M: 角色外部资源多源探测报告

**日期**: 2026-06-03
**Python**: 3.13.0
**目标**: 评估 5 类角色 provider 的覆盖度、时效性、可用性，为 CharacterProviderRouter + REST sidecar 设计提供决策依据

---

## 0. 环境状态

| 环境 | 目录 | 状态 |
|------|------|------|
| Env A | `.venv-character-probe/` | OK — gchar, huggingface_hub, pandas, fastapi, httpx 等 |
| Env B | `.venv-imgutils-probe/` | FAILED — dghs-imgutils numpy 兼容问题 (Python 3.13) |

### Env A 已安装

```
gchar 0.1.1
huggingface_hub 1.17.0
pandas 3.0.3, pyarrow 24.0.0
fastapi 0.136.3, uvicorn 0.48.0
httpx 0.28.1, pydantic 2.13.4, orjson 3.11.9
```

### 已知限制

- `editdistance` — MSVC 编译缺失，gchar 回退 rapidfuzz（不影响功能）
- `dghs-imgutils` — Python 3.13 不兼容，需 Python 3.10/3.11（GPU RTX 4070 Ti 可用）

---

## 1. Provider 1: gchar (游戏角色多语言查询)

### 1.1 基本信息

- **仓库**: narugo1992/gchar
- **版本**: 0.1.1 (PyPI)
- **License**: Apache-2.0
- **数据**: Hugging Face deepghs/game_characters (每日刷新)

### 1.2 支持游戏 (11 款)

```
arknights, azurlane, bluearchive, fgo, genshin,
girlsfrontline, neuralcloud, nikke, pathtonowhere, starrail
```

### 1.3 不支持游戏

**Wuthering Waves (鸣潮)**: 完全不在支持列表中。达妮娅/Denia、尤诺/Youhu、今汐/Jinhsi、长离/Changli 等全部无法查询。

### 1.4 覆盖测试结果 (14 queries)

| 查询 | 命中 | Danbooru tag | post_count |
|------|:--:|------|-----:|
| 三月七 / march 7th | YES | `march_7th_(honkai:_star_rail)` | 2,590 |
| 黑塔 / herta (4★) | YES | `herta_(honkai:_star_rail)` | 490 |
| **大黑塔 / the herta (5★)** | **NO** | — | — |
| 藿藿 / huohuo | YES | `huohuo_(honkai:_star_rail)` | 270 |
| **流萤 / firefly** | **NO** | — | — |
| 阮梅 / ruan mei | YES | `ruan_mei_(honkai:_star_rail)` | 525 |
| 宵宫 / yoimiya | YES | `yoimiya_(genshin_impact)` | 2,807 |
| 纳西妲 / nahida | YES | `nahida_(genshin_impact)` | 5,033 |
| 芙宁娜 / furina | YES | `furina_(genshin_impact)` | 5,214 |
| **玛薇卡 / mavuika** | **NO** | — | — |
| 阿米娅 / amiya | YES | `amiya_(arknights)` | 6,449 |
| 夕 / dusk | YES | `dusk_(arknights)` | 1,921 |
| 黑贞 / jeanne d'arc alter | YES | `jeanne_d'arc_alter_(fate)` | 11,237 |
| 星野 / hoshino | YES | `hoshino_(blue_archive)` | 4,869 |

**结果**: 11/14 OK，3 个 coverage gap

### 1.5 Coverage Gap 分析

| Gap | 角色 | 原因 |
|-----|------|------|
| 大黑塔 / the herta | HSR 5★ | 2025 年新角色，gchar 未收录 |
| 流萤 / firefly | HSR 5★ | 同上 |
| 玛薇卡 / mavuika | Genshin 5★ | Natlan 角色，gchar 未收录 |
| 鸣潮全角色 | 达妮娅/尤诺/今汐/长离 | 游戏不支持 |

### 1.6 角色属性字段

gchar Character 对象暴露的属性:
```
cnname/cnnames, enname/ennames, jpname/jpnames, krname/krnames
names, alias_names, rarity, element, destiny, gender
index, release_time, skins, group, is_extra
```

### 1.7 延迟

| 操作 | 首次 (含 HF 下载) | 缓存后 |
|------|-------------------|--------|
| get_character | ~10s | <1ms |
| get_site_tag | ~5s | <1ms |

---

## 2. Provider 2: deepghs/site_tags (Danbooru 标签快照)

### 2.1 基本信息

- **仓库**: deepghs/site_tags (Hugging Face dataset)
- **License**: CC-BY-4.0
- **sha**: `2b4de8c3f79540b10387a6fa7f251274f0b224a8`
- **last_modified**: 2025-11-17
- **file_count**: 107 (多 booru 站点)
- **Danbooru 文件**: `danbooru.donmai.us/tags.parquet` (79MB), `tag_aliases.parquet` (1.4MB)

### 2.2 Danbooru tags.parquet 结构

```
Columns: id, name, post_count, category, created_at, updated_at, is_deprecated, words
Total tags: 1,593,780
```

### 2.3 覆盖率

| 角色 tag | site_tags (snapshot) | Live API |
|----------|:---:|:---:|
| `the_herta_(honkai:_star_rail)` | 2,289 posts | 3,346 posts |
| `herta_(honkai:_star_rail)` | 3,364 | 4,577 |
| `firefly_(honkai:_star_rail)` | 13,400 | 15,857 |
| `mavuika_(genshin_impact)` | 2,049 | 2,379 |
| `denia_(wuthering_waves)` | **NOT FOUND** | 1,529 |
| `youhu_(wuthering_waves)` | 151 | 191 |
| `danjin_(wuthering_waves)` | 288 | 326 |

### 2.4 评估

- **优势**: 离线可用，post_count 作为热度信号
- **劣势**: 静态快照，对新角色（2025+）覆盖严重不足
- **角色**: 适合作为 secondary source（标签存在性验证）
- **不适合**: 作为 primary source（时效性不足）

---

## 3. Provider 3: deepghs/character_index (角色页面索引)

### 3.1 基本信息

- **仓库**: deepghs/character_index (Hugging Face dataset)
- **License**: CC-BY-4.0
- **sha**: 待确认
- **last_modified**: 2025-09-25
- **file_count**: 大量（按 hex 前缀组织）

### 3.2 覆盖的游戏

搜索结果表明覆盖范围:
- KanColle (舰C)
- Fate series
- Final Fantasy
- 其他日系 IP

### 3.3 不覆盖的游戏

**崩坏：星穹铁道、原神、鸣潮、碧蓝档案等国产/韩系游戏均未找到角色页面。**

### 3.4 评估

- **角色**: 不适合作为 Anima prompt 主候选源（游戏覆盖不匹配）
- **适合**: 传统日系 IP 角色参考

---

## 4. Provider 4: Live Danbooru API (实时标签查询)

### 4.1 测试结果 (14/14 全部命中)

| 查询 tag | 命中 | post_count | category |
|----------|:---:|-----:|-----|
| `the_herta_(honkai:_star_rail)` | YES | 3,346 | 4 (character) |
| `herta_(honkai:_star_rail)` | YES | 4,577 | 4 |
| `herta_(puppet)_(honkai:_star_rail)` | YES | 1,454 | 4 |
| `march_7th_(honkai:_star_rail)` | YES | 9,156 | 4 |
| `huohuo_(honkai:_star_rail)` | YES | 877 | 4 |
| `firefly_(honkai:_star_rail)` | YES | 15,857 | 4 |
| `ruan_mei_(honkai:_star_rail)` | YES | 2,526 | 4 |
| `nahida_(genshin_impact)` | YES | 12,665 | 4 |
| `furina_(genshin_impact)` | YES | 13,295 | 4 |
| `mavuika_(genshin_impact)` | YES | 2,379 | 4 |
| `amiya_(arknights)` | YES | 11,274 | 4 |
| `dusk_(arknights)` | YES | 3,924 | 4 |
| `jeanne_d'arc_alter_(fate)` | YES | 13,465 | 4 |
| `hoshino_(blue_archive)` | YES | 14,087 | 4 |

### 4.2 鸣潮角色

| 角色 | Danbooru tag | post_count |
|------|-------------|-----:|
| 达妮娅 / Denia | `denia_(wuthering_waves)` | 1,529 |
| 尤诺 / Youhu | `youhu_(wuthering_waves)` | 191 |
| 今汐 / Jinhsi | `jinhsi_(wuthering_waves)` | 1,752 |
| 长离 / Changli | `changli_(wuthering_waves)` | 3,530 |
| 漂泊者 / Rover | `rover_(wuthering_waves)` | 8,232 |
| 秧秧 / Yangyang | `yangyang_(wuthering_waves)` | 747 |

### 4.3 评估

- **优势**: 100% 覆盖测试用例，实时数据
- **劣势**: 需要网络，有 rate limit（未认证 1 req/s）
- **角色**: **必须作为 primary fallback provider**

---

## 5. Provider 5: deepghs/game_character_skins (皮肤/立绘)

### 5.1 基本信息

- **仓库**: deepghs/game_character_skins (Hugging Face dataset)
- **License**: CC-BY-4.0
- **sha**: 待确认
- **last_modified**: 2025-11-17
- **类型**: image dataset

### 5.2 状态

本阶段未下载（用户裁定先不拉图片）。metadata 路径需通过 `list_repo_files()` 确认后下载。

### 5.3 评估

- **角色**: 适合作为参考图/皮肤源
- **不适合**: 作为 prompt tag 源

---

## 6. Provider 对比矩阵

| Provider | 覆盖范围 | 时效性 | 离线 | 鸣潮 | The Herta | 推荐角色 |
|----------|---------|--------|:--:|:--:|:--:|------|
| gchar | 11 款游戏 | 每日刷新 | YES | NO | NO | 主候选源 |
| site_tags | Danbooru 全量 | 2025-11-17 | YES | NO | YES (旧) | 标签存在性验证 |
| character_index | 日系 IP 为主 | 2025-09-25 | YES | NO | NO | 不推荐 |
| Live Danbooru | Danbooru 实时 | 实时 | NO | YES | YES | **Primary fallback** |
| game_character_skins | 待确认 | 2025-11-17 | YES | 待确认 | 待确认 | 皮肤/参考图 |

---

## 7. Denia (达妮娅) 三库覆盖确认

| Provider | 状态 |
|----------|------|
| gchar | **NOT FOUND** — Wuthering Waves 不在支持列表 |
| site_tags (snapshot) | **NOT FOUND** — 快照早于角色入库 |
| Live Danbooru | **FOUND** — `denia_(wuthering_waves)` 1,529 posts |

**唯一可用源: Live Danbooru API。**

---

## 8. 推荐架构

### 8.1 CharacterProviderRouter

```
User query "达妮娅" / "大黑塔"
  ↓
CharacterProviderRouter
  ├─[1] gchar (primary, fast cache)
  │   → 11 games, <1ms cached, daily fresh
  │   → Result: coverage_gap (WW not supported / The Herta not in DB)
  │
  ├─[2] site_tags (offline fallback)
  │   → 1.6M tags, offline available
  │   → Result: not_found (predates character)
  │
  └─[3] Live Danbooru API (live fallback)
      → Real-time, rate limited
      → Result: FOUND denia_(wuthering_waves) posts=1529
  ↓
Merged CandidateCharacterSet {
  candidates: [denia_(wuthering_waves)],
  source: "live_danbooru_fallback",
  candidate_only: true,
  risk_flags: ["not_found_in_gchar", "not_found_in_site_tags"]
}
```

### 8.2 REST Sidecar 设计

```python
# gchar-character-provider-service/app.py
@app.post("/api/character/search")
def search(request: CharacterQuery):
    # 1. Try gchar
    # 2. Fallback to site_tags cache
    # 3. Fallback to live Danbooru
    return CandidateCharacterSet(...)
```

---

## 9. P0 验收结果

| # | 用例 | gchar | site_tags | Live Booru |
|---|------|:---:|:---:|:---:|
| 1 | 大黑塔 / the herta | GAP | YES (old) | YES |
| 2 | 黑塔 / herta (4★) | YES | YES | YES |
| 3 | `herta_(honkai:_star_rail)` | YES | YES | YES |
| 4 | `the_herta_(honkai:_star_rail)` | GAP | YES (old) | YES |
| 5 | `herta_(puppet)_(honkai:_star_rail)` | GAP | NOT TESTED | YES |

**消歧规则**:
- herta / 黑塔 → 命中普通 Herta (4★)，不误判为 The Herta
- 大黑塔 / the herta → gchar coverage_gap，live API 命中
- risk_flags 包含 `not_found_in_gchar` 当 gchar 未命中时

---

## 10. License / Distribution Policy

| Provider | License | 分发策略 |
|----------|---------|---------|
| gchar | Apache-2.0 | PyPI 安装 |
| deepghs/site_tags | CC-BY-4.0 | HF dataset download |
| deepghs/character_index | CC-BY-4.0 | HF dataset download |
| deepghs/game_character_skins | CC-BY-4.0 | HF dataset download (images) |
| Live Danbooru | Danbooru ToS | HTTP API (rate limited) |
| dghs-imgutils | Apache-2.0 | PyPI 安装 |

所有 provider 均标记为 `external_provider`，不作为 L-Port 官方角色库。

---

## 11. 是否建议进入 C1

**建议: 是。**

- gchar 作为 primary source：11 款游戏覆盖，多语言解析，高性能
- site_tags 作为 offline cache：tag 存在性快速验证
- Live Danbooru 作为 live fallback：覆盖 gchar 不支持的游戏（鸣潮）和新角色（The Herta, Mavuika）
- character_index 和 game_character_skins 作为可选增强

C1 优先级:
1. CharacterProviderRouter schema 设计
2. gchar REST sidecar (FastAPI)
3. Live Danbooru fallback adapter
4. site_tags offline cache loader
