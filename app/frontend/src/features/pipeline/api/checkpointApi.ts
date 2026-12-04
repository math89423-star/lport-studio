/**
 * Checkpoint Inspect/Edit/Rerun API
 *
 * Phase 3+4: 检查点视察、编辑、重跑 endpoints。
 */

import axios from 'axios'

const WF_BASE = '/api/workflow-runs'

// ── Types ──────────────────────────────────────────────────────────

export interface EditableFieldMeta {
  json_path: string
  edit_mode: 'editable' | 'readonly' | 'select_candidate' | 'edit_as_unverified' | 'edit_params_only'
  invalidate_scope: 'downstream' | 'resolver_reverify' | 'renderer_rerun' | 'linter_rerun' | 'self'
  user_label: string
  help_text: string
}

export interface DownstreamImpact {
  downstream_nodes: string[]
  count: number
}

export interface CheckpointInspectResponse {
  found: boolean
  run_id: string
  node_id: string
  node_type: string
  status: string
  input_hash: string | null
  output_hash: string | null
  output: Record<string, any> | null
  editable_fields: EditableFieldMeta[]
  downstream_impact: DownstreamImpact
}

export interface EditCheckpointPayload {
  edit_type: 'edit_output'
  patch: Record<string, any>
  base_revision: number
  edit_reason: string
}

export interface EditCheckpointResponse {
  run_id: string
  node_id: string
  new_input_hash: string
  new_output_hash: string
  stale_count: number
  stale_nodes: string[]
  invalid_scopes: string[]
  warnings: string[]
}

export interface RerunCheckpointPayload {
  base_revision: number
  params_patch?: Record<string, any> | null
}

export interface RerunCheckpointResponse {
  run_id: string
  node_id: string
  stale_count: number
  stale_nodes: string[]
  message: string
}

/** 422 校验失败的错误体 */
export interface CheckpointValidationError {
  valid: false
  errors: string[]
  warnings: string[]
  invalid_scopes: string[]
  modified_field_count: number
}

// ── API Functions ─────────────────────────────────────────────────

/** 获取节点 checkpoint 详情 */
export async function fetchCheckpoint(
  runId: string,
  nodeId: string,
): Promise<CheckpointInspectResponse> {
  const response = await axios.get(`${WF_BASE}/${runId}/checkpoints/${nodeId}`)
  return response.data.data
}

/** 编辑节点 checkpoint 输出 */
export async function editCheckpoint(
  runId: string,
  nodeId: string,
  payload: EditCheckpointPayload,
): Promise<EditCheckpointResponse> {
  const response = await axios.post(`${WF_BASE}/${runId}/checkpoints/${nodeId}/edit`, payload)
  return response.data.data
}

/** 重跑节点（标记 stale + 返回下游列表；需随后调用 resume 实际执行） */
export async function rerunCheckpoint(
  runId: string,
  nodeId: string,
  payload: RerunCheckpointPayload,
): Promise<RerunCheckpointResponse> {
  const response = await axios.post(`${WF_BASE}/${runId}/checkpoints/${nodeId}/rerun`, payload)
  return response.data.data
}
