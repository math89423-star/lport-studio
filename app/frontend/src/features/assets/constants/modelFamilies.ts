/**
 * 模型族系 (ArchitectureFamily) 前端统一常量
 *
 * 权威源: app/backend/src/domain/assets/asset_card.py ArchitectureFamily
 * 所有组件必须通过此文件取 label / group / sort order，禁止硬编码。
 *
 * 旧值兼容:
 *   - sdxl3 → 显示为 SD3（legacy alias，不再作为推荐值）
 *   - 未知值 → getModelFamilyLabel() 优雅降级为原始值大写
 */

import type { ArchitectureFamily } from '../assetCard.types'

// ─── 显示标签映射 ─────────────────────────────────────────────────

/** ArchitectureFamily 枚举值 → 用户可读的显示名 */
export const MODEL_FAMILY_LABELS: Record<string, string> = {
  // Stable Diffusion 基础系
  sd15: 'SD 1.5',
  sd2: 'SD 2.x',
  sdxl: 'SDXL',
  sd3: 'SD3',
  sd35: 'SD3.5',
  stable_cascade: 'Stable Cascade',

  // SDXL 派生 / 二次元生态
  pony: 'Pony',
  illustrious: 'Illustrious',
  noobai: 'NoobAI',
  animagine: 'Animagine',

  // Flux.1 系
  flux1_dev: 'FLUX.1 Dev',
  flux1_schnell: 'FLUX.1 Schnell',
  flux1_pro: 'FLUX.1 Pro',
  flux1_krea: 'FLUX.1 Krea',
  flux1_kontext: 'FLUX.1 Kontext',
  flux1_fill: 'FLUX.1 Fill',
  flux1_redux: 'FLUX.1 Redux',
  flux1_canny_depth: 'FLUX.1 Canny / Depth',

  // Flux.2 系
  flux2_dev: 'FLUX.2 Dev',
  flux2_pro: 'FLUX.2 Pro',
  flux2_max: 'FLUX.2 Max',
  flux2_flex: 'FLUX.2 Flex',
  flux2_klein_9b: 'FLUX.2 Klein 9B',
  flux2_klein_4b: 'FLUX.2 Klein 4B',

  // Anima / 新二次元
  anima: 'Anima',

  // 新一代图像模型
  qwen_image: 'Qwen Image',
  hidream: 'HiDream',
  hunyuan_image: 'Hunyuan Image',
  kolors: 'Kolors',
  pixart: 'PixArt',
  playground: 'Playground',

  // 兜底
  other: 'Other',

  // Legacy alias: 旧值 sdxl3 不再作为推荐值，映射到 SD3
  sdxl3: 'SD3 (Legacy)',
  // Flux 旧值兼容
  flux: 'Flux (Legacy)',
  flux_kontext: 'Flux Kontext (Legacy)',
  flux_krea: 'Flux Krea (Legacy)',
  flux_klein: 'Flux Klein (Legacy)',
}

// ─── 分组定义 ─────────────────────────────────────────────────────

export interface FamilyGroup {
  group: string
  families: ArchitectureFamily[]
}

/** ArchitectureFamily 分组，用于下拉菜单 optgroup 和分类筛选 */
export const MODEL_FAMILY_GROUPS: FamilyGroup[] = [
  {
    group: 'Stable Diffusion Legacy',
    families: ['sd15', 'sd2', 'stable_cascade'],
  },
  {
    group: 'SDXL / SDXL Anime',
    families: ['sdxl', 'pony', 'illustrious', 'noobai', 'animagine'],
  },
  {
    group: 'SD3.x',
    families: ['sd3', 'sd35'],
  },
  {
    group: 'Flux.1 Main',
    families: ['flux1_dev', 'flux1_schnell', 'flux1_pro', 'flux1_krea'],
  },
  {
    group: 'Flux.1 Tools / Edit',
    families: ['flux1_kontext', 'flux1_fill', 'flux1_redux', 'flux1_canny_depth'],
  },
  {
    group: 'Flux.2 Main / API',
    families: ['flux2_dev', 'flux2_pro', 'flux2_max', 'flux2_flex'],
  },
  {
    group: 'Flux.2 Klein',
    families: ['flux2_klein_9b', 'flux2_klein_4b'],
  },
  {
    group: 'Anime / Illustration',
    families: ['anima'],
  },
  {
    group: 'New Image Models',
    families: ['qwen_image', 'hidream', 'hunyuan_image', 'kolors', 'pixart', 'playground'],
  },
  {
    group: 'Other',
    families: ['other'],
  },
]

// ─── 排序权重 ─────────────────────────────────────────────────────

/** ArchitectureFamily 排序顺序（分组间按此权重，组内保持 GROUP 定义顺序） */
export const MODEL_FAMILY_SORT_ORDER: Record<string, number> = {
  // Stable Diffusion Legacy
  sd15: 10, sd2: 11, stable_cascade: 12,
  // SDXL / SDXL Anime
  sdxl: 20, pony: 21, illustrious: 22, noobai: 23, animagine: 24,
  // SD3.x
  sd3: 30, sd35: 31,
  // Flux.1 Main
  flux1_dev: 40, flux1_schnell: 41, flux1_pro: 42, flux1_krea: 43,
  // Flux.1 Tools / Edit
  flux1_kontext: 44, flux1_fill: 45, flux1_redux: 46, flux1_canny_depth: 47,
  // Flux.2 Main / API
  flux2_dev: 50, flux2_pro: 51, flux2_max: 52, flux2_flex: 53,
  // Flux.2 Klein
  flux2_klein_9b: 54, flux2_klein_4b: 55,
  // Anime / Illustration
  anima: 60,
  // New Image Models
  qwen_image: 70, hidream: 71, hunyuan_image: 72, kolors: 73, pixart: 74, playground: 75,
  // Other
  other: 99,
}

// ─── 徽章样式映射 ─────────────────────────────────────────────────

/** ArchitectureFamily → Tailwind CSS 徽章class（可按需覆盖默认翠绿色） */
export const MODEL_FAMILY_BADGE_CLASS: Record<string, string> = {
  // Stable Diffusion 基础系
  sd15: 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/30',
  sd2: 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/30',
  sdxl: 'bg-teal-500/20 text-teal-400 border border-teal-500/30',
  sd3: 'bg-teal-500/20 text-teal-400 border border-teal-500/30',
  sd35: 'bg-teal-500/20 text-teal-400 border border-teal-500/30',
  stable_cascade: 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/30',

  // SDXL 派生 / 二次元生态
  pony: 'bg-amber-500/20 text-amber-400 border border-amber-500/30',
  illustrious: 'bg-violet-500/20 text-violet-400 border border-violet-500/30',
  noobai: 'bg-rose-500/20 text-rose-400 border border-rose-500/30',
  animagine: 'bg-fuchsia-500/20 text-fuchsia-400 border border-fuchsia-500/30',

  // Flux.1 系
  flux1_dev: 'bg-blue-500/20 text-blue-400 border border-blue-500/30',
  flux1_schnell: 'bg-blue-500/20 text-blue-400 border border-blue-500/30',
  flux1_pro: 'bg-blue-500/20 text-blue-400 border border-blue-500/30',
  flux1_krea: 'bg-blue-500/20 text-blue-400 border border-blue-500/30',
  flux1_kontext: 'bg-blue-500/20 text-blue-400 border border-blue-500/30',
  flux1_fill: 'bg-blue-500/20 text-blue-400 border border-blue-500/30',
  flux1_redux: 'bg-blue-500/20 text-blue-400 border border-blue-500/30',
  flux1_canny_depth: 'bg-blue-500/20 text-blue-400 border border-blue-500/30',

  // Flux.2 系
  flux2_dev: 'bg-indigo-500/20 text-indigo-400 border border-indigo-500/30',
  flux2_pro: 'bg-indigo-500/20 text-indigo-400 border border-indigo-500/30',
  flux2_max: 'bg-indigo-500/20 text-indigo-400 border border-indigo-500/30',
  flux2_flex: 'bg-indigo-500/20 text-indigo-400 border border-indigo-500/30',
  flux2_klein_9b: 'bg-indigo-500/20 text-indigo-400 border border-indigo-500/30',
  flux2_klein_4b: 'bg-indigo-500/20 text-indigo-400 border border-indigo-500/30',

  // Anima
  anima: 'bg-pink-500/20 text-pink-400 border border-pink-500/30',

  // 新一代图像模型
  qwen_image: 'bg-purple-500/20 text-purple-400 border border-purple-500/30',
  hidream: 'bg-purple-500/20 text-purple-400 border border-purple-500/30',
  hunyuan_image: 'bg-orange-500/20 text-orange-400 border border-orange-500/30',
  kolors: 'bg-yellow-500/20 text-yellow-400 border border-yellow-500/30',
  pixart: 'bg-lime-500/20 text-lime-400 border border-lime-500/30',
  playground: 'bg-sky-500/20 text-sky-400 border border-sky-500/30',

  // 兜底
  other: 'bg-gray-500/20 text-gray-400 border border-gray-500/30',
}

const DEFAULT_BADGE_CLASS = 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'

// ─── 统一访问函数 ─────────────────────────────────────────────────

/**
 * 获取 ArchitectureFamily 值的显示标签。
 * 旧值别名 (sdxl3) 和未知值都会优雅降级，不会返回 undefined。
 */
export function getModelFamilyLabel(family: string | null | undefined): string {
  if (!family) return ''
  // 优先查标签表
  if (family in MODEL_FAMILY_LABELS) {
    return MODEL_FAMILY_LABELS[family]
  }
  // 未知值：原始值首字母大写作为 fallback
  return family.charAt(0).toUpperCase() + family.slice(1)
}

/**
 * 获取 ArchitectureFamily 的徽章 CSS class。
 */
export function getModelFamilyBadgeClass(family: string): string {
  return MODEL_FAMILY_BADGE_CLASS[family] || DEFAULT_BADGE_CLASS
}

/**
 * 所有预定义的 ArchitectureFamily 值（不含 legacy alias）。
 * 用于下拉框等需要枚举完整列表的场景。
 */
export const ALL_STANDARD_FAMILIES: string[] = MODEL_FAMILY_GROUPS.flatMap(g => g.families)

// ─── 兼容架构矩阵 ──────────────────────────────────────────────────

/**
 * 架构兼容组（细粒度）。
 *
 * 与展示分组不同：展示组可以合并（如 SDXL / SDXL Anime），
 * 但兼容组只包含架构上确实可交叉加载的族系。
 *
 * 原则:
 *   - SD Legacy (sd15/sd2/stable_cascade) — 各成一组，不互相兼容
 *   - SDXL 派生系 — 归入一组（共享 SDXL 架构，LoRA 可交叉加载）
 *   - SD3 vs SD3.5 — 各成一组（MMDiT vs MMDiT-X 架构不同）
 *   - Flux.1 Main (dev/schnell) — 同一基础架构
 *   - Flux.1 Tools — 各成一组（编辑/控制类，不等同文生图 checkpoint）
 *   - Flux.2 Main — 同一基础架构（API/服务变体共享底座）
 *   - Flux.2 Klein — 小模型线，不与 Flux.2 Main 强兼容
 */
const FAMILY_COMPAT_GROUPS: string[][] = [
  // SD Legacy — 各成一组
  ['sd15'],
  ['sd2'],
  ['stable_cascade'],
  // SDXL 派生 — 共享 SDXL 架构，可交叉加载
  ['sdxl', 'pony', 'illustrious', 'noobai', 'animagine'],
  // SD3.x — 各成一组
  ['sd3'],
  ['sd35'],
  // Flux.1 Main — dev/schnell 共享基础架构
  ['flux1_dev', 'flux1_schnell'],
  ['flux1_pro'],
  ['flux1_krea'],
  // Flux.1 Tools — 各成一组
  ['flux1_kontext'],
  ['flux1_fill'],
  ['flux1_redux'],
  ['flux1_canny_depth'],
  // Flux.2 Main — 共享底座
  ['flux2_dev', 'flux2_pro', 'flux2_max', 'flux2_flex'],
  // Flux.2 Klein — 各成一组
  ['flux2_klein_9b'],
  ['flux2_klein_4b'],
  // 独立模型
  ['anima'],
  ['qwen_image'],
  ['hidream'],
  ['hunyuan_image'],
  ['kolors'],
  ['pixart'],
  ['playground'],
]

/** family → 其兼容组索引（预计算，O(1) 查表） */
const FAMILY_TO_COMPAT_INDEX: Record<string, number> = {}
FAMILY_COMPAT_GROUPS.forEach((group, i) => {
  group.forEach(f => { FAMILY_TO_COMPAT_INDEX[f] = i })
})

/**
 * 获取与指定 architecture_family 互相兼容的所有族系列表。
 *
 * 边界规则:
 *   - 未选族系 (null / undefined / '') → 展示全部（无筛选上下文）
 *   - other → 只展示 ['other']（不等于"展示全部"）
 *   - 已知族系 → 返回同兼容组内所有族系（含自身）
 *   - 自定义未知值 → 返回 ['other']（保守归入 other）
 */
export function getCompatibleFamilies(family: string | null | undefined): string[] {
  if (!family) return ALL_STANDARD_FAMILIES
  if (family === 'other') return ['other']
  const idx = FAMILY_TO_COMPAT_INDEX[family]
  if (idx !== undefined) return [...FAMILY_COMPAT_GROUPS[idx]]
  // 未知值（自定义输入）：归入 other
  return ['other']
}
