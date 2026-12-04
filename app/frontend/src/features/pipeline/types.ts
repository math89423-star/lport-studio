/**
 * 管线节点类型定义
 */

import type { DataType } from './datatypes.generated'

export interface NodeMetadata {
  name: string
  displayName: string
  version: string
  author: string
  description: string
  icon?: string
  tags: string[]
  category: 'builtin' | 'plugin' | 'param_schema' | 'workflow_template'
  role?: string  // 节点角色：input | process | output | side_effect | branch | blocking
  provider?: string  // 🆕 P2 阶段补充：云端 provider 标识
  engineType?: string  // 🆕 P2 阶段补充：引擎类型
  thumbnailUrl?: string  // 🆕 缩略图 URL（参数单节点左上角展示）
  workflowTemplateId?: string  // 🆕 关联的工作流模板 ID
}

export interface NodeSchema {
  type: string
  properties: Record<string, any>
  required?: string[]
}

export interface PortDefinition {
  key: string
  label: string
  dataType: string
  cardinality?: 'one' | 'many'
  required?: boolean
  default?: any
  description?: string
  format?: string
  enum?: any[]
  minValue?: number
  maxValue?: number
  pinnable?: boolean
  importance?: number
  defaultPinned?: boolean
  advanced?: boolean
  group?: string
  displayOrder?: number
  classType?: string
}

export interface PluginManifest {
  metadata: NodeMetadata
  inputs: PortDefinition[]
  outputs: PortDefinition[]
}

export interface NodeDefinition {
  type: string
  metadata: NodeMetadata
  inputSchema: NodeSchema
  outputSchema: NodeSchema
  parameterConfig?: Record<string, ParameterConfig>
  manifest?: PluginManifest  // 🆕 新增 Manifest 字段（优先读取）
}

export interface ParameterConfig {
  pinnable: boolean
  importance: number
  defaultPinned: boolean
  advanced?: boolean
}

/** Pipeline 节点的 data 字段完整类型 */
export interface PipelineNodeData {
  label?: string
  description?: string
  customDescription?: string
  nodeType?: string
  category?: 'builtin' | 'plugin' | 'param_schema' | 'workflow_template'
  icon?: string
  thumbnailUrl?: string
  inputs?: Record<string, any>[]
  outputs?: Record<string, any>[]
  params?: Record<string, any>
  pinnedParams?: string[]
  pinnedOutputs?: string[]
  connectedInputs?: Record<string, any>
  paramSources?: Record<string, string>
  paramSchemaId?: string
  param_schema_id?: string
  result?: Record<string, any>
  status?: 'idle' | 'queued' | 'running' | 'success' | 'error' | 'skipped'
  engineType?: string
  provider?: string
  role?: string
}

export interface PipelineNode {
  id: string
  type: string
  position: { x: number; y: number }
  data: PipelineNodeData
}

export interface PipelineEdge {
  id: string
  source: string
  target: string
  sourceHandle?: string
  targetHandle?: string
}

export interface PipelineConfig {
  nodes: PipelineNode[]
  edges: PipelineEdge[]
}

export interface ExecuteResult {
  success: boolean
  data?: any
  error?: string
}

export interface CanvasTab {
  id: string
  label: string
  type: 'draft' | 'queue'
  queueItemId?: string
}

export interface QueueItem {
  id: string
  name: string
  status: 'pending' | 'running' | 'paused' | 'completed' | 'failed' | 'cancelled'
  phase: 'queued' | 'executing' | 'waiting_comfyui' | null
  nodes: any[]
  edges: any[]
  config: { nodes: any[]; edges: any[] }
  result: ExecuteResult | null
  error: string | null
  hasComfyUI: boolean
  comfyuiInstanceIds: string[]
  createdAt: number
  startedAt: number | null
  completedAt: number | null
  runId: string | null  // 后端 workflow_run.id，用于跨刷新恢复
  /** Phase 6: 暂停节点 ID + 原因（来自后端 paused_at_node_id / pause_reason） */
  pausedNodeId?: string | null
  pauseReason?: string | null
  /** 节点 ID 反向映射: 队列项 remappedId → 草稿 originalId */
  idMap?: Record<string, string>
}

/** 后端 WorkflowRun 类型 */
export interface WorkflowRun {
  id: string
  status: string
  nodes_json: any[]
  edges_json: any[]
  final_output: any
  started_at: string | null
  completed_at: string | null
  created_at: string | null
  updated_at: string | null
}

/** 后端 NodeRun 类型 */
export interface NodeRun {
  id: string
  workflow_run_id: string
  node_id: string
  node_type: string
  status: string
  engine_type: string | null
  attempt: number
  input_snapshot: any
  output_snapshot: any
  error_code: string | null
  failure_reason: string | null
  retryable: boolean | null
  started_at: string | null
  completed_at: string | null
}

/** 断点 */
export interface Breakpoint {
  id: string
  run_id: string
  node_id: string
  scope: 'run' | 'template'
  mode: 'pause_after'
  source: 'user_manual' | 'node_requested'
  gate_policy: 'global_barrier' | 'descendants_only'
  active: boolean
  created_at: string | null
  updated_at: string | null
}

// 导出 DataType 类型（从生成文件）
export type { DataType }
