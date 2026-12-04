// features/templates/types.ts

// ---- 三级分组类型与常量 ----

export type EngineScope = 'local' | 'cloud'
export type MediaType = 'image' | 'video'
/** 任务类型值 — 不再硬编码，用户可自由增删 */
export type TaskType = string

export interface TaskTypeOption {
  value: string
  label: string
  /** true = 系统默认，false = 用户自定义 */
  builtin: boolean
}

export const ENGINE_SCOPE_OPTIONS: Array<{ value: EngineScope; label: string; icon: string }> = [
  { value: 'local', label: '本地引擎', icon: 'Monitor' },
  { value: 'cloud', label: '云端引擎', icon: 'Cloud' },
]

export const MEDIA_TYPE_OPTIONS: Array<{ value: MediaType; label: string; icon: string }> = [
  { value: 'image', label: '图像', icon: 'Image' },
  { value: 'video', label: '视频', icon: 'Film' },
]

/** 系统预设任务类型（不可删除的基准集） */
export const DEFAULT_TASK_TYPE_OPTIONS: Record<MediaType, TaskTypeOption[]> = {
  image: [
    { value: 'txt2img', label: '文生图', builtin: true },
    { value: 'img2img', label: '图生图', builtin: true },
    { value: 'inpaint', label: '局部重绘', builtin: true },
    { value: 'upscale', label: '超清放大', builtin: true },
    { value: 'preprocess', label: '预处理', builtin: true },
    { value: 'custom', label: '自定义', builtin: true },
  ],
  video: [
    { value: 'txt2video', label: '文生视频', builtin: true },
    { value: 'img2video', label: '图生视频', builtin: true },
    { value: 'video2video', label: '视频转绘', builtin: true },
    { value: 'frame_interp', label: '帧插值', builtin: true },
    { value: 'custom_video', label: '自定义', builtin: true },
  ],
}

/** @deprecated 兼容旧代码，新代码请用 useTaskTypeFilter 动态管理 */
export const TASK_TYPE_OPTIONS: Record<MediaType, TaskTypeOption[]> = DEFAULT_TASK_TYPE_OPTIONS

// ---- 模型族 (model_family) ----
// 与 assetCard.types.ts ArchitectureFamily 保持一致 (权威源: backend domain/assets/asset_card.py)

export type ModelFamily = string

export const MODEL_FAMILY_OPTIONS: Array<{ value: string; label: string }> = [
  { value: '', label: '未设定' },

  // Stable Diffusion 基础系
  { value: 'sd15', label: 'SD 1.5' },
  { value: 'sd2', label: 'SD 2.x' },
  { value: 'sdxl', label: 'SDXL' },
  { value: 'sd3', label: 'SD3' },
  { value: 'sd35', label: 'SD3.5' },
  { value: 'stable_cascade', label: 'Stable Cascade' },

  // SDXL 派生 / 二次元生态
  { value: 'pony', label: 'Pony' },
  { value: 'illustrious', label: 'Illustrious' },
  { value: 'noobai', label: 'NoobAI' },
  { value: 'animagine', label: 'Animagine' },

  // Flux.1 系
  { value: 'flux1_dev', label: 'FLUX.1 Dev' },
  { value: 'flux1_schnell', label: 'FLUX.1 Schnell' },
  { value: 'flux1_pro', label: 'FLUX.1 Pro' },
  { value: 'flux1_krea', label: 'FLUX.1 Krea' },
  { value: 'flux1_kontext', label: 'FLUX.1 Kontext' },
  { value: 'flux1_fill', label: 'FLUX.1 Fill' },
  { value: 'flux1_redux', label: 'FLUX.1 Redux' },
  { value: 'flux1_canny_depth', label: 'FLUX.1 Canny/Depth' },

  // Flux.2 系
  { value: 'flux2_dev', label: 'FLUX.2 Dev' },
  { value: 'flux2_pro', label: 'FLUX.2 Pro' },
  { value: 'flux2_max', label: 'FLUX.2 Max' },
  { value: 'flux2_flex', label: 'FLUX.2 Flex' },
  { value: 'flux2_klein_9b', label: 'FLUX.2 Klein 9B' },
  { value: 'flux2_klein_4b', label: 'FLUX.2 Klein 4B' },

  // Anima
  { value: 'anima', label: 'Anima' },

  // 新一代图像模型
  { value: 'qwen_image', label: 'Qwen Image' },
  { value: 'hidream', label: 'HiDream' },
  { value: 'hunyuan_image', label: 'Hunyuan Image' },
  { value: 'kolors', label: 'Kolors' },
  { value: 'pixart', label: 'PixArt' },
  { value: 'playground', label: 'Playground' },

  // 兜底
  { value: 'other', label: 'Other' },
]

export type GroupStats = Record<string, Record<string, Record<string, number>>>

/**
 * 参数面单摘要（用于模板卡片展示）
 */
export interface ParamSchemaSummary {
  id: string
  name: string
  isDefault: boolean
  fieldCount: number
  hiddenCount: number
  thumbnailUrl?: string
}

/**
 * 模板卡片数据结构
 */
export interface TemplateCard {
  id: string
  name: string
  description: string
  thumbnail: string
  /** 后端是否真的存有用户上传/生成的封面；false 时前端使用设计占位，不请求黑底兜底图 */
  hasThumbnail?: boolean
  category: string
  tags: string[]

  // 三级分组
  engineScope: EngineScope
  mediaType: MediaType
  taskType: TaskType

  // 工作流组件状态
  hasApiWorkflow: boolean
  hasFrontendWorkflow: boolean

  // 参数面单列表
  paramSchemas: ParamSchemaSummary[]

  // 默认参数面单的可见参数（用于快速试用）
  exposedParams?: ExposedParam[]

  // 内置模板标记
  isBuiltin?: boolean

  // 模型家族标记 (sdxl, sd15, flux, etc.)
  modelFamily?: string

  // 决策标签
  difficulty: 'beginner' | 'intermediate' | 'advanced'
  gpuCompatibility: {
    minVRAM: number
    recommended: string[]
    tested: string[]
  }

  // 统计数据
  stats: {
    usageCount: number
    rating: number
    ratingCount: number
    favorites: number
  }

  // 元数据
  author: string
  createdAt: string
  updatedAt: string
  version: string

  // 快速试用相关
  quickTryEnabled: boolean
  quickTryParams?: Record<string, any>
}

/**
 * 暴露的参数定义
 */
export interface ExposedParam {
  key: string
  label: string
  type: string
  format?: string
  default: any
  inject: Array<{
    node_id: string
    field: string
    class_type?: string
  }>
  hidden?: boolean
  required?: boolean
  min?: number
  max?: number
  step?: number
  options?: string[]
  asset_category?: string
  description?: string
  group?: string
  display_order?: number
  slot_index?: number | null
  semantic_role?: string
  confidence?: string
  locked?: boolean
  value_type?: string
  builtin?: boolean
}

/**
 * 模板分类
 */
export interface TemplateCategory {
  id: string
  name: string
  icon: string
  count: number
}

/**
 * 筛选条件
 */
export interface TemplateFilters {
  engineScope?: EngineScope
  mediaType?: MediaType
  taskType?: TaskType
  category?: string
  difficulty?: string[]
  minVRAM?: number
  tags?: string[]
  search?: string
  sortBy?: 'popular' | 'recent' | 'rating' | 'name'
}

/**
 * 快速试用表单数据
 */
export interface QuickTryFormData {
  templateId: string
  params: Record<string, any>
  targetProbe?: string
}

/**
 * 快速试用结果
 */
export interface QuickTryResult {
  taskId: string
  status: 'pending' | 'running' | 'completed' | 'failed'
  imageUrl?: string
  error?: string
}

// ---- 管线 Workflow 模板（本系统节点化管线） ----

/**
 * 管线 workflow 模板
 * 存储本项目节点化管线编辑器搭出的 workflow，与 ComfyUI 参数单模板完全解耦
 */
export interface PipelineWorkflowTemplate {
  id: string
  name: string
  description: string
  nodes: any[]       // VueFlow nodes（同 PipelineView 格式）
  edges: any[]       // VueFlow edges
  tags: string[]
  nodeCount: number
  thumbnail?: string // base64 封面图（可选）
  isFavorited?: boolean  // 是否收藏
  createdAt: string  // ISO
  updatedAt: string  // ISO
}

/** localStorage key 前缀 */
export const PIPELINE_WF_PREFIX = 'lport_pipeline_workflow_'

/** 用于 PipelineView 加载桥接的特殊 key */
export const PIPELINE_LOAD_TARGET_KEY = 'lport_pipeline_load_target'
