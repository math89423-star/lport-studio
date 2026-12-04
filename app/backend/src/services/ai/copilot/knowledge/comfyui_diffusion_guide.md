# ComfyUI × Diffusion 参数知识库

> 二次元 Anime 模型族专精。数据交叉验证于 2026-06，来源标注于各节。
> 此文档供 Agent 按需检索，不塞入 system prompt。

---

## §1 采样器速查

### 通用二次元采样器

| 采样器 | 质量 | 速度 | 推荐 Steps | 适用场景 |
|--------|------|------|-----------|---------|
| **Euler a** | ★★★★ | ★★★★★ | 20–30 | 二次元通用首选，快速预览 |
| **DPM++ 2M Karras** | ★★★★★ | ★★★ | 25–35 | 高质量出图，细节丰富 |
| **DPM++ 2M SDE Karras** | ★★★★★ | ★★★ | 25–35 | 更锐利，背景表现好 |
| **UniPC** | ★★★★★ | ★★★★ | 15–30 | 低步数高效率，接近 DPM++ 质量 |
| **DDIM** | ★★★ | ★★★★ | 20–50 | 确定性高，可复现，但略平淡 |

### 调度器搭配

| 采样器 | 推荐调度器 | 备注 |
|--------|-----------|------|
| Euler a | normal / SGM Uniform | SGM Uniform 适用于 V-Pred 模型 |
| DPM++ 2M | Karras | 行业标准组合 |
| UniPC | ddim_uniform / Karras | ddim_uniform 低步数更稳 |

> **来源**: [Apatero Sampler Guide 2025](https://apatero.com/blog/comfyui-sampler-selection-guide-2025), [Civitai RES4LYF Guide](https://civitai.com/articles/19156), ComfyUI 官方文档

---

## §2 各模型族最优参数

### SDXL 1.0 Base (基础模型)

SDXL 1.0 是 Stability AI 发布的基础模型，Animagine/Pony/Illustrious/NoobAI 均基于此架构微调。1024×1024 原生训练。

| 参数 | 推荐值 | 来源 |
|------|--------|------|
| **采样器** | `DPM++ 2M Karras` (通用), `Euler` (二次元), `Euler a` (快速) | [ComfyUI SDXL Docs](https://deepwiki.com/comfyanonymous/ComfyUI_examples/5.1-sdxl-workflows) |
| **Steps** | 20–35 (甜点 25), DPM++ 比 Euler a 少 3–5 步等效 | [CSDN 参数调优](https://blog.csdn.net/2301_80471322/article/details/159987869) |
| **CFG** | 5.0–8.5 (默认 7.0), 二次元 7.5–8.5, 写实 6.5–7.5 | 同上 |
| **分辨率** | 1024² 原生，多种宽高比 (§5) | 官方 |
| **CLIP Skip** | **1** (SDXL 默认) | 官方 |
| **VAE** | `sdxl_vae.safetensors` (通常内置) | — |

**SDXL 专有规则:**
- 提示词偏好: 自然语言 + 标签混合，逗号分隔。不推荐纯标签堆砌
- CFG + Steps 联动: CFG 每 +1，Steps 应 +3 给模型更多"消化"时间
- SDXL Turbo/Lightning LoRA: Euler + SGM Uniform, 4–8 steps, CFG 1–2
- Base + Refiner 两阶段: 先 Base 跑 0→20 steps, Refiner 接 20→25 steps
- 分辨率严格 64 的倍数，偏离原生比例可能造成重复身体

### Anima 族 (Anima / SilverMoonMix / Anima Evolved)

| 参数 | 推荐值 | 来源 |
|------|--------|------|
| **采样器** | `er_sde` (官方默认), `euler_a`, `uni_pc` + `ddim_uniform` | [HF Anima #165](https://huggingface.co/circlestone-labs/Anima/discussions/165) |
| **调度器** | 默认 / beta57 (油画感) | 同上 |
| **Steps** | 30–50 (官方), 25–35 (社区甜点) | [HF Anima README](https://huggingface.co/circlestone-labs/Anima) |
| **CFG** | 4–6 (base), 4–5 (SilverMoonMix) | [Civitai SilverMoonMix](https://civitai.com/models/2639339) |
| **分辨率** | 1024² ± 30%, max 1536² | 官方 model card |
| **VAE** | `qwen_image_vae.safetensors` (专属) | 官方 ComfyUI 安装说明 |
| **负向词** | 官方推荐不加或极少。`worst quality, low quality, score_1, score_2, score_3, artist name` | 官方 README |

**Anima 专属特性:**
- 基于 NVIDIA Cosmos，2B 参数，非 SDXL 架构
- 画师 tag 必须 `@` 前缀 (如 `@kantoku`)，不加则风格权重极低
- 标签用小写**空格**分隔，非下划线
- 提示词顺序: `[质量词] → [人数] → [角色token] → [外观绑定句] → [系列] → @[画师] → [自然语言≥2句]`
- 自然语言至少 2 句，短 prompt 出意外结果
- 不做写实，纯二次元

### Animagine XL 4.0 / 4.0 Opt

| 参数 | 推荐值 | 来源 |
|------|--------|------|
| **采样器** | `Euler a` (推荐), `DPM++ 2M SDE` + `beta` (Opt 版) | [Cagliostro Lab Guide](https://cagliostrolab.net/posts/optimizing-animagine-xl-40-in-depth-guideline-and-update) |
| **Steps** | 25–28 |
| **CFG** | 5–7 (Euler a), 4–6 (DPM SDE) |
| **分辨率** | 1024×1024 原生，多种宽高比 |
| **CLIP Skip** | 2 |
| **负向词** | `lowres, bad anatomy, bad hands, text, error, missing finger, extra digits, fewer digits, cropped, worst quality, low quality, low score, bad score, average score, signature, watermark, username, blurry` |

**Animagine 专有规则:**
- SDXL 架构
- 质量词放在提示词**末尾**（非开头！放开头会破坏画师标签）
- 首标签必须是 `1girl`/`1boy`/`1other`
- 分级标签: `safe` / `sensitive`（公开安全内容）
- 年份标签可用: `year 2025` 等
- 画师格式: **裸标签** (如 `ciloranko`)，放在前中部，禁放末尾
- 标签格式: Danbooru 逗号分隔，全小写

### Pony Diffusion V6 XL

| 参数 | 推荐值 | 来源 |
|------|--------|------|
| **采样器** | `Euler a` (默认), `DPM++ 2M Karras` | [SeaArt Pony Guide](https://www.seaart.ai/zhCN/articleDetail/cs60u1te878c738ddq7g) |
| **Steps** | 25–30 (Euler a), 20–35 均可 |
| **CFG** | 7–8.5 |
| **分辨率** | 1024×1024 原生 |
| **CLIP Skip** | **2** (强制！否则模糊低质) |
| **VAE** | `sdxl_vae` |

**Pony 专有规则:**
- SDXL 架构
- 质量词: `score_9, score_8_up, score_7_up` (最少 3 个)。只用 `score_9` 效果极弱
- 来源标签 (紧跟质量词): `source_anime` / `source_furry` / `source_cartoon` / `source_pony`
- 分级标签: `safe` / `sensitive`（公开安全内容）
- 画师格式: `by 画师名` (如 `by kantoku`)
- 负向词通常不需要。最多加简单 `ugly, deformed`
- 不能生成写实图片

### Illustrious / NoobAI (Epsilon 变体)

| 参数 | 推荐值 | 来源 |
|------|--------|------|
| **采样器** | `Euler a` + `SGM Uniform` 或 `normal` | Civitai 社区共识 |
| **Steps** | 20–30 |
| **CFG** | 5–7 |
| **CLIP Skip** | 2 |
| **标签格式** | Danbooru 下划线，全小写 |
| **画师格式** | 裸标签 `kantoku` |

### NoobAI V-Pred 变体

**⚠️ 参数体系完全不同！**

| 参数 | 推荐值 | 来源 |
|------|--------|------|
| **采样器** | `Euler a` (强制) | Civitai 社区共识 |
| **调度器** | `SGM Uniform` (**强制**，否则输出崩坏) |
| **Steps** | 6–16 (甜点 8–12), 低至 4–6 也可用 |
| **CFG** | **1.0–1.5** (甜点 1.07–1.3) |
| **Zero Terminal SNR** | **ON** |
| **CLIP Skip** | 2 |

> **来源**: diffus.me, Civitai/CivArchive 多个 NoobAI V-Pred 模型页

### Flux.1 族 (Flux.1 Dev / Schnell / Anime LoRA)

Black Forest Labs 发布的新一代架构，**非 SDXL**。12B 参数，VRAM 需求高。
二次元需加载 Anime LoRA (如 AniFlux、MJanime、Pinkie Retro Anime)。

| 参数 | 推荐值 | 来源 |
|------|--------|------|
| **采样器** | `Euler` (通用默认) | [Civitai AniFlux](https://civitai.com/models/1416723/aniflux) |
| **调度器** | `Simple` 或 `Beta` |
| **Steps** | 20–35 (甜点 25–30)，Fast 模型可 8–16 |
| **CFG** | **3.5** (二次元甜点), 通用 3.5–7.5 |
| **分辨率** | 1024² 原生，支持多种宽高比 |
| **LoRA 权重** | 0.5–1.3 (强风格 1.0, 轻风格 0.5–0.6) |

**Flux 专有规则:**
- CFG 远低于 SDXL (3.5 vs 7.0)，用 SDXL CFG 值会导致严重过饱和
- 提示词偏好: **自然语言描述**为主，非标签堆砌。推荐以 "This is a digital highly detailed anime-style illustration..." 起头
- Schnell (蒸馏版): 4–8 steps, CFG 1.0。Dev (开发版): 20–30 steps, CFG 3.5
- VRAM 需求: 12B 模型 ≈ 16–24GB。ComfyUI 需用 GGUF 量化版 (<12GB)
- Filename 模式不同于 SDXL，用独立的 Flux 加载节点

> **来源**: Civitai Flux 模型页, diffus.me, [ComfyUI Flux 社区](https://civitai.com/models/1793130/flux-anime-77oussamr)

---

## §3 CFG Scale 详解

### 什么是 CFG

Classifier-Free Guidance。控制模型对提示词的遵循程度:
- **低 CFG (1–4)**: 创意自由，可能偏离 prompt
- **中 CFG (5–8)**: 平衡点，大多数模型甜点
- **高 CFG (9–15)**: 强遵循 prompt，但可能过饱和/烧焦/失真
- **超高 CFG (>15)**: 破坏性，latent 烧毁

### 各模型族 CFG 对照

| 模型族 | 推荐范围 | 甜点 | 注意事项 |
|--------|---------|------|---------|
| **SDXL 1.0 Base** | 5.0–8.5 | 7.0 | 二次元偏 7.5–8.5, 写实偏 6.5–7.5 |
| **Anima** | 4–6 | 4–5 | 支持 CFG++ (< 2) |
| **Animagine** | 5–7 | 6 | Euler a 可到 8.5 |
| **Pony** | 7–8.5 | 7–8 | 偏低会模糊 |
| **Illustrious eps** | 5–7 | 6–7 | |
| **NoobAI V-Pred** | 1.0–1.5 | 1.2 | 绝不能用 CFG 7！ |
| **Flux.1** | 3.5–7.5 | 3.5 | 二次元甜点 3.5, 通用可到 7.5 |

### 调试方法

1. 固定 seed，CFG 从低到高扫一遍
2. 找到刚好不出伪影的最高值
3. 以 0.5 为步长微调

> **来源**: [Apatero CFG Guide 2025](https://apatero.com/blog/cfg-scale-optimal-settings-guide-2025), [Runware CFG Guide](https://runware.ai/docs/learn/cfg-scale)

---

## §4 Steps 详解

### 步数通用规则

- **< 15**: 欠采样，模糊缺细节
- **15–25**: 快速预览，质量可用
- **25–35**: 大部分模型甜点
- **35–50**: 高质量，收益递减
- **> 50**: 几乎无提升，浪费算力

### 各模型族 Steps 对照

| 模型族 | 最少 | 推荐 | 最高有效 |
|--------|------|------|---------|
| **SDXL 1.0 Base** | 15 | 20–35 (甜点 25) | 40 |
| **Anima** | 20 | 30–35 | 50 |
| **Animagine** | 20 | 25–28 | 35 |
| **Pony** | 15 | 25–30 | 40 |
| **Illustrious eps** | 15 | 20–28 | 35 |
| **NoobAI V-Pred** | 4 | 8–12 | 16 |
| **Flux.1** | 20 | 25–30 | 40 |

### 采样器对步数的影响

| 采样器 | 最低可用 | 推荐 |
|--------|---------|------|
| Euler a | 10 | 20–30 |
| DPM++ 2M | 15 | 25–35 |
| UniPC | 8 | 15–25 |
| DDIM | 15 | 20–30 |

> **来源**: [CSDN SDXL 调优表](https://blog.csdn.net/2301_80471322/article/details/159987869), [DeepWiki ComfyUI SDXL](https://deepwiki.com/comfyanonymous/ComfyUI_examples/5.1-sdxl-workflows)

---

## §5 分辨率与宽高比

### SDXL 架构 (Animagine / Pony / Illustrious / NoobAI)

SDXL 在 1024×1024 (~1MP) 训练，最佳分辨率保持总像素接近此值。

| 宽高比 | 分辨率 | 场景 |
|--------|--------|------|
| 1:1 | 1024×1024 | 方形默认 |
| 7:9 | 896×1152 | 竖屏角色 |
| 9:7 | 1152×896 | 横屏场景 |
| 2:3 | 832×1216 | 高挑角色 |
| 3:2 | 1216×832 | 宽幅场景 |
| 4:7 | 768×1344 | 细长竖屏 |
| 7:4 | 1344×768 | 宽幅横屏 |

- 所有尺寸必须能被 **64** 整除
- 偏离原生比例 → 可能出现重复身体/畸形

### Anima 架构

| 参数 | 值 |
|------|-----|
| 范围 | 512² – 1536² |
| 甜点 | ~1MP (1024×1024, 896×1152) |
| 高分辨率 | 需要两次 hires fix：1.5× → 指定目标 |

> **来源**: 各模型官方 model card

---

## §6 VAE

### 什么是 VAE

编解码器，负责 latent ↔ pixel 转换。影响色彩饱和度、对比度、细节锐度。

### 各模型族 VAE

| 模型族 | VAE | 备注 |
|--------|-----|------|
| **SDXL 1.0 Base** | `sdxl_vae.safetensors` | 通常内置 |
| **Anima** | `qwen_image_vae.safetensors` | 专属，不兼容 SDXL VAE |
| **SDXL 衍生 (Animagine/Pony/Illustrious)** | `sdxl_vae.safetensors` | 大多数内置 |
| **Flux.1** | 内置 (Ae) | 16ch VAE, 不兼容 SDXL VAE |
| **二次元通用** | `WD-KL-F8-Anime2` | 开源 anime VAE (仅 SDXL 系) |

### 常见 VAE 问题

| 症状 | 原因 | 修复 |
|------|------|------|
| 图像灰暗/褪色 | VAE 缺失或未加载 | 检查 VAE 节点 |
| 色彩过饱和/烧焦 | SD1.5 VAE 用在 SDXL | 换 sdxl_vae |
| 灰块/色块 | VAE NaN 错误 | `--no-half-vae` 启动参数 |

> **来源**: [GitHub AUTOMATIC1111 #17126](https://github.com/AUTOMATIC1111/stable-diffusion-webui/issues/17126)

---

## §7 CLIP Skip

### 什么是 CLIP Skip

控制跳过 CLIP 文本编码器最后 N 层。层越深越"字面"理解 prompt。

| CLIP Skip | 效果 |
|-----------|------|
| 1 (SDXL 默认) | 严格遵循 prompt |
| 2 (二次元常用) | 更灵活，更多创意空间 |

### 各模型族 CLIP Skip

| 模型族 | 推荐 |
|--------|------|
| **SDXL 1.0 Base** | **1** (默认) |
| **Pony** | **2** (强制，否则模糊) |
| **Illustrious / NoobAI** | 2 |
| **Animagine** | 2 |
| **Anima** | 不适用 (Qwen 文本编码器，非 CLIP) |
| **Flux.1** | 不适用 (T5 + CLIP 双编码器) |

---

## §8 Hi-res Fix (高清修复)

### 推荐参数

| 参数 | 推荐值 |
|------|--------|
| **放大算法** | R-ESRGAN 4x+ Anime6B (二次元) |
| **放大倍率** | 1.5–2.0× |
| **降噪强度** | 0.3–0.55 |
| **Hires Steps** | 8–12 |
| **Hires CFG** | 与基础相同或稍低 |

### Anima 特殊说明

- 单次 hires fix 上限约 **1.5×**
- 推荐两次: 第一次 1.5× multiplier → 第二次直接指定目标分辨率 (如 2160)

---

## §9 排错清单

### 图模糊 / 缺细节
- [ ] Steps ≥ 20
- [ ] CFG ≥ 4 (Epsilon), CFG ≥ 1.0 (V-Pred)
- [ ] 分辨率 ≥ 768
- [ ] VAE 正确加载

### 色彩异常 / 过饱和
- [ ] CFG ≤ 8 (大多数), CFG ≤ 6 (Anima)
- [ ] SDXL VAE 未被 SD1.5 VAE 替换
- [ ] 添加 `--no-half-vae` 启动参数

### 手部畸形
- [ ] 负向词添加 `bad hands, mutated hands, missing fingers, extra fingers`
- [ ] 降低 LoRA 权重 (1.0 → 0.6–0.8)
- [ ] 尝试不同 seed (某些 seed 天然手好)

### 脸不像 / 角色走形
- [ ] 检查 Anima 模型是否加了 `appearance_binding_sentence`
- [ ] 检查角色 token 是否正确 (调用 `lookup_character`)
- [ ] 降低 CFG (过高会强化"平均脸")

### 多角色混乱
- [ ] 使用区域提示词 (Regional Prompting)
- [ ] 降低 CFG
- [ ] 增加 Steps

### NoobAI V-Pred 输出崩坏
- [ ] 调度器必须是 `SGM Uniform`
- [ ] CFG 必须在 1.0–1.5
- [ ] Zero Terminal SNR = ON

---

## §10 快速预设卡

### 🎯 SDXL 1.0 日常出图
```
采样器: DPM++ 2M Karras / Euler (二次元)
Steps: 25
CFG: 7.0 (通用) / 8.0 (二次元)
分辨率: 1024×1024
CLIP Skip: 1
```

### 🎯 Anima 日常出图
```
采样器: er_sde / euler_a
Steps: 30
CFG: 4.5
分辨率: 896×1152
VAE: qwen_image_vae
```

### 🎯 Animagine 日常出图
```
采样器: Euler a
Steps: 28
CFG: 6
CLIP Skip: 2
```

### 🎯 Pony 日常出图
```
采样器: Euler a
Steps: 28
CFG: 7.5
CLIP Skip: 2
```

### 🚀 NoobAI V-Pred 极速出图
```
采样器: Euler a
调度器: SGM Uniform (强制)
Steps: 10
CFG: 1.2
Zero Terminal SNR: ON
CLIP Skip: 2
```

### 🌸 Flux.1 二次元出图
```
采样器: Euler
调度器: Simple
Steps: 28
CFG: 3.5
LoRA 权重: 1.0 (AniFlux / MJanime)
```

### 🧪 高质量出图
```
采样器: DPM++ 2M Karras
Steps: 35
CFG: 6–7
分辨率: 1024×1024
Hires Fix: R-ESRGAN 4x+ Anime6B, 1.5×, denoise 0.4
```
