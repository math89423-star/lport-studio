// frontend/src/core/api/plan.ts
/**
 * Plan API 封装（v3 新增）
 *
 * 对应后端路由: /api/copilot/plan/*
 * 对应契约: copilot_v3_three_stage.md §4.3
 */

// ============================================
// 类型定义
// ============================================

export interface DimensionTags {
  tags: string[]
  locked: boolean
  lock_reason: 'manual_override' | 'llm_rewrite' | null
  seed_tags: string[] | null
  position_fixed: boolean
}

export interface ArtistChainTags extends DimensionTags {
  weights: Record<string, number>
}

export interface NegativeTags {
  base_line: string[]
  anatomy_baseline: string[]
  custom_tags: string[]
  locked: boolean
}

export type EngineFamily = 'sdxl' | 'pony' | 'illustrious' | 'animagine' | 'noobai' | 'flux' | 'nano_banana' | 'anima'

export interface SegmentedTags {
  engine_family: EngineFamily
  model_family: string
  aspect_ratio: string
  dimension_order: string[]
  dimensions: Record<string, DimensionTags | ArtistChainTags>
  break_points: string[]
  negative: NegativeTags
}

export interface GenerationPlanV3 {
  plan_id: string
  intent_id: string
  created_at: string
  updated_at: string
  primary_stage: {
    engine: string
    template_id: string
    param_schema_id?: string
    params: Record<string, unknown>
    segmented_tags?: SegmentedTags
    prompt_preview: { positive: string; negative: string }
  }
  refinement_suggestions: unknown[]
  decision_log: Record<string, unknown>
}

// ============================================
// API 函数
// ============================================

/**
 * 读取完整 Plan
 */
export async function getPlan(planId: string): Promise<GenerationPlanV3> {
  const response = await fetch(`/api/copilot/plan/${planId}`)
  if (!response.ok) {
    const error = await response.json().catch(() => ({ error: 'Failed to get plan' }))
    throw new Error(error.error || 'Failed to get plan')
  }
  const result = await response.json()
  return result.data
}

/**
 * 整体保存 Plan
 */
export async function savePlan(
  planId: string,
  segmentedTags: SegmentedTags
): Promise<GenerationPlanV3> {
  const response = await fetch(`/api/copilot/plan/${planId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ segmented_tags: segmentedTags }),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({ error: 'Failed to save plan' }))
    throw new Error(error.error || 'Failed to save plan')
  }
  const result = await response.json()
  return result.data
}

/**
 * 手写覆盖某维度 tags（0 次 LLM）
 */
export async function updateTagsManual(
  planId: string,
  dim: string,
  tags: string[]
): Promise<{ dimension: DimensionTags; prompt_preview: { positive: string; negative: string } }> {
  const response = await fetch(`/api/copilot/plan/${planId}/dimension/${dim}/tags`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ tags }),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({ error: 'Failed to update tags' }))
    throw new Error(error.error || 'Failed to update tags')
  }
  const result = await response.json()
  return result.data
}

/**
 * Stage 3 LLM 种子重编排（1 次 LLM）
 */
export async function rewriteDimensionWithSeed(
  planId: string,
  dim: string,
  seedTags: string[]
): Promise<{
  dimension: DimensionTags
  reasoning: string
  prompt_preview: { positive: string; negative: string }
}> {
  const response = await fetch(`/api/copilot/plan/${planId}/dimension/${dim}/rewrite`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ seed_tags: seedTags }),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({ error: 'Failed to rewrite dimension' }))
    throw new Error(error.error || 'Failed to rewrite dimension')
  }
  const result = await response.json()
  return result.data
}

/**
 * 调整 dimension_order（0 次 LLM）
 */
export async function reorderDimensions(
  planId: string,
  dimensionOrder: string[]
): Promise<{ dimension_order: string[]; prompt_preview: { positive: string; negative: string } }> {
  const response = await fetch(`/api/copilot/plan/${planId}/reorder`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ dimension_order: dimensionOrder }),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({ error: 'Failed to reorder' }))
    throw new Error(error.error || 'Failed to reorder')
  }
  const result = await response.json()
  return result.data
}

/**
 * 编辑 negative 区（0 次 LLM）
 */
export async function updateNegative(
  planId: string,
  customTags: string[],
  locked?: boolean
): Promise<{ negative: NegativeTags; prompt_preview: { positive: string; negative: string } }> {
  const body: Record<string, unknown> = { custom_tags: customTags }
  if (locked !== undefined) body.locked = locked

  const response = await fetch(`/api/copilot/plan/${planId}/negative`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({ error: 'Failed to update negative' }))
    throw new Error(error.error || 'Failed to update negative')
  }
  const result = await response.json()
  return result.data
}
