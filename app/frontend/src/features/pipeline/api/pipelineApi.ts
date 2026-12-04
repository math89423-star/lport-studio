/**
 * 管线 API 服务
 */

import axios from 'axios'
import type { NodeDefinition, PipelineConfig, ExecuteResult, WorkflowRun, NodeRun, Breakpoint } from '../types'

const API_BASE = '/api/pipeline'
const WF_BASE = '/api/workflow-runs'

/**
 * 获取所有可用插件
 */
export async function fetchPlugins(): Promise<NodeDefinition[]> {
  const response = await axios.get(`${API_BASE}/plugins`)
  return response.data.data
}

/**
 * 执行管线
 */
export interface ExecuteOptions {
  signal?: AbortSignal
  sessionId?: string
  [key: string]: any
}

export async function executePipeline(
  config: PipelineConfig,
  options?: ExecuteOptions
): Promise<ExecuteResult> {
  const { signal, ...contextRest } = options || {}

  const payload = {
    nodes: config.nodes.map(node => ({
      id: node.id,
      type: node.type,
      position: node.position,
      data: node.data
    })),
    edges: config.edges.map(edge => ({
      from: edge.source,
      to: edge.target,
      sourceHandle: (edge as any).sourceHandle ?? null,
      targetHandle: (edge as any).targetHandle ?? null,
    })),
    context: contextRest
  }

  try {
    const response = await axios.post(`${API_BASE}/execute`, payload, {
      signal,
      timeout: 15 * 60 * 1000,  // 15 分钟超时（VBS 管线需 2+ 次 LLM 调用）
    })
    return {
      success: response.data.message === 'success',
      data: response.data.data
    }
  } catch (error: any) {
    if (error?.code === 'ERR_CANCELED' || error?.name === 'CanceledError') {
      return { success: false, error: 'cancelled' }
    }
    if (error?.code === 'ECONNABORTED' || error?.code === 'ETIMEDOUT') {
      return { success: false, error: '管线执行超时（15 分钟），请检查后端服务状态或简化管线后重试' }
    }
    return {
      success: false,
      error: error.response?.data?.error || error.message
    }
  }
}

/** 获取单个 workflow_run */
export async function fetchWorkflowRun(runId: string): Promise<WorkflowRun> {
  const response = await axios.get(`${WF_BASE}/${runId}`)
  return response.data.data
}

/** 获取 workflow_run 的所有 node_runs */
export async function fetchNodeRuns(runId: string): Promise<NodeRun[]> {
  const response = await axios.get(`${WF_BASE}/${runId}/nodes`)
  return response.data.data
}

/** 取消 workflow_run */
export async function cancelWorkflowRun(runId: string): Promise<void> {
  await axios.post(`${WF_BASE}/${runId}/cancel`)
}

// ── Phase 1+2: Breakpoints ────────────────────────────────────────

/** 获取 run 的所有活跃断点 */
export async function fetchBreakpoints(runId: string): Promise<Breakpoint[]> {
  const response = await axios.get(`${WF_BASE}/${runId}/breakpoints`)
  return response.data.data
}

/** 创建断点 */
export async function createBreakpoint(
  runId: string,
  nodeId: string,
  source: 'user_manual' | 'node_requested' = 'user_manual',
): Promise<Breakpoint> {
  const response = await axios.post(`${WF_BASE}/${runId}/breakpoints`, {
    node_id: nodeId,
    source,
    gate_policy: 'global_barrier',
  })
  return response.data.data
}

/** 取消断点 */
export async function deleteBreakpoint(runId: string, breakpointId: string): Promise<void> {
  await axios.delete(`${WF_BASE}/${runId}/breakpoints/${breakpointId}`)
}

// ── Phase 1+2: Pause / Resume ─────────────────────────────────────

/** 暂停 workflow_run */
export async function pauseWorkflowRun(runId: string, nodeId?: string): Promise<void> {
  await axios.post(`${WF_BASE}/${runId}/pause`, {
    node_id: nodeId,
    pause_reason: 'user_manual',
  })
}

/** 续跑 workflow_run */
export async function resumeWorkflowRun(runId: string, baseRevision?: number): Promise<void> {
  await axios.post(`${WF_BASE}/${runId}/resume`, {
    base_revision: baseRevision,
  })
}
