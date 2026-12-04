// features/library/types.ts

/** 模版暴露的单个参数定义 */
export interface ExposedParam {
  key: string
  label: string
  type?: string
  default?: any
  options?: Array<string | { label: string; value: any }>
  [key: string]: any
}

/** 模版信息（来自后端 template_info） */
export interface TemplateInfo {
  id: string
  name: string
  category: string
  icon: string
  exposed_params: ExposedParam[]
}

/**
 * 历史记录项
 */
export interface HistoryItem {
  id: string
  image_url: string
  thumbnail_url?: string

  // 生成参数（参数单，键为 exposed_param.key）
  params: Record<string, any>

  // 工作流信息
  workflow_json?: any
  template_id?: string
  template_name?: string
  template_info?: TemplateInfo

  // 元数据
  task_type: string
  status: string
  kind?: string
  video_url?: string
  gpu_name?: string
  display_name?: string

  // 用户标注
  tags: string[]
  notes?: string
  is_favorite: boolean

  // 时间戳
  created_at: string
  completed_at?: string
  generation_time?: number
}

/**
 * 筛选条件
 */
export interface LibraryFilters {
  search?: string
  tags?: string[]
  kind?: string
  is_favorite?: boolean
  date_from?: string
  date_to?: string
  template_id?: string
  sortBy?: 'date' | 'generation_time'
  sortOrder?: 'asc' | 'desc'
}

/** 标签及其出现次数 */
export interface TagInfo {
  name: string
  count: number
}

export interface LibraryResponse {
  items: HistoryItem[]
  total: number
  page: number
  page_size: number
  all_tags: TagInfo[]
  stats: { total: number; favorites: number; avgRating: number; totalTime: number }
}

/**
 * 对比项
 */
export interface CompareItem {
  id: string
  image_url: string
  params: Record<string, any>
}

/**
 * 参数差异
 */
export interface ParamDiff {
  key: string
  label: string
  values: Array<{
    itemId: string
    value: any
    changed: boolean
  }>
}

/**
 * 批量操作
 */
export interface BatchOperation {
  action: 'tag' | 'favorite' | 'delete' | 'export'
  itemIds: string[]
  data?: any
}

/**
 * 导出选项
 */
export interface ExportOptions {
  format: 'zip' | 'json'
  include_images: boolean
  include_params: boolean
  include_workflows: boolean
}
