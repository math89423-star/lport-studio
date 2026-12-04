/**
 * API 类型定义
 */

// 工作流相关类型
export interface WorkflowJSON {
  nodes?: WorkflowNode[]
  links?: WorkflowLink[]
  last_node_id?: number
  [key: string]: any
}

export interface WorkflowNode {
  id: number
  type: string
  pos?: [number, number]
  size?: [number, number]
  flags?: Record<string, any>
  order?: number
  mode?: number
  inputs?: any[]
  outputs?: any[]
  properties?: Record<string, any>
  widgets_values?: any[]
  [key: string]: any
}

export interface WorkflowLink {
  id: number
  origin_id: number
  origin_slot: number
  target_id: number
  target_slot: number
  type?: string
}

// 扫描工作流相关
export interface ScanWorkflowPayload {
  workflow: WorkflowJSON
  gpu_id?: string | number
}

export interface ScanWorkflowResult {
  success: boolean
  exposed_params?: any[]
  suggestions?: string[]
  error?: string
  [key: string]: any
}

// 模板相关
export interface TemplateData {
  name: string
  description?: string
  workflow: WorkflowJSON
  raw_workflow?: any
  exposed_params: any[]
  requires_image?: boolean
  [key: string]: any
}

export interface TemplateCatalog {
  templates: TemplateItem[]
  total: number
}

export interface TemplateItem {
  id: string
  name: string
  description?: string
  thumbnail?: string
  category?: string
  tags?: string[]
  [key: string]: any
}

// 生成任务相关
export interface GenerateTaskPayload {
  template_id: string
  params: Record<string, any>
  gpu_id?: string | number
}

export interface GenerateTaskResult {
  task_id: string
  status: 'pending' | 'running' | 'completed' | 'failed'
  message?: string
  [key: string]: any
}

// GPU 资源路径
export interface GpuAssetPaths {
  paths: Record<string, string[]>
}

// 环境诊断
export interface WorkflowEnvironmentCheck {
  workflow: WorkflowJSON
  gpu_id: string | number
}

export interface DiagnosticReportPayload {
  workflow: WorkflowJSON
  gpu_id: string | number
  available_vram_mb: number
}

export interface DiagnosticReport {
  vram_usage?: any
  environment_check?: any
  suggestions?: string[]
  [key: string]: any
}

// 环境对齐
export interface AlignEnvironmentPayload {
  gpu_id: string | number
  git_urls: string[]
}

export interface AlignEnvironmentResult {
  success: boolean
  installed?: string[]
  failed?: string[]
  message?: string
  [key: string]: any
}

// 草稿模板
export interface DraftTemplatePayload {
  name?: string
  description?: string
  workflow: WorkflowJSON
  raw_workflow?: any
  exposed_params: any[]
  requires_image?: boolean
}

export interface DraftTemplateResult {
  draft_id: string
  message?: string
  [key: string]: any
}
