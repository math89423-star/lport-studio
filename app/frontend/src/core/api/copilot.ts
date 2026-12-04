// frontend/src/core/api/copilot.ts
/**
 * Copilot API 封装
 *
 * 对应后端路由: /api/copilot/intent/*
 */

import { get, post, put, del, patch } from '@/utils/request'

export interface AssetPack {
  checkpoint?: {
    name: string
    metadata?: any
  }
  loras?: Array<{
    name: string
    strength?: number
    metadata?: any
  }>
  controlnets?: Array<{
    name: string
    metadata?: any
  }>
}

export interface ReferenceImage {
  url: string
  role: 'pose_reference' | 'outfit_reference' | 'scene_reference'
  vlm_description?: string
}

export interface BaseImage {
  url: string
  source: 'upload' | 'previous_generation' | 'external'
  metadata?: {
    positive_prompt?: string
    negative_prompt?: string
    natural_language_description?: string
    parameters?: {
      cfg_scale?: number
      steps?: number
      denoise?: number
      sampler?: string
      seed?: number
    }
  }
}

export interface MaskImage {
  url: string
  invert: boolean
}

export interface StructuredIntent {
  intent_id: string
  session_id: string
  schema_version: string
  created_at: string
  updated_at: string
  variant_index: number
  variant_name: string
  status?: 'draft' | 'clarified' | 'synthesized' | 'executed'
  raw_inputs: {
    text_fragments: Array<{
      content: string
      timestamp: string
      turn_index: number
    }>
    images: {
      base_image?: BaseImage
      mask_image?: MaskImage
      reference_images: ReferenceImage[]
    }
  }
  asset_pack: AssetPack
  panoramic_narrative_cn?: string  // v2.0 新增：150-300字中文全景叙事
  panoramic_narrative_en?: string  // v2.0 新增：对应英文翻译
  user_stated_fields?: string[]  // v3.0 Pass B-1 新增：LLM 自报的用户原话字段路径列表
  dimensions: {
    entity_count: DimensionField
    character: DimensionField
    composition: DimensionField
    pose: DimensionField
    outfit: DimensionField
    scene: DimensionField
    lighting: DimensionField
    style: DimensionField
    custom: DimensionField  // v2.0 新增：自定义维度
  }
  lineage: {
    origin: string
    parent_intent_id: string | null
    fork_reason: string | null
  }
  meta_notes: any[]
  precision_pins: any[]
  tags: string[]
  saved_as_personal_template: boolean
  personal_template_name: string | null
  generation_plan: any | null
  generated_task_ids: string[]
}

export interface DimensionField {
  values: Record<string, any>
  provenance: Record<string, string>
  reasoning: string | null
  description?: string // 🆕 添加可选的 description 字段
  precision_pins: any[]
}

export interface CreateIntentRequest {
  session_id: string
  raw_text: string
  command_type?: 'work' | 'change' | 'refine' | 'variant' | 'lora' | 'style' | 'ref' | 'none'
  command_args?: string
  current_intent_id?: string
  base_image?: BaseImage
  mask_image?: MaskImage
  reference_images?: ReferenceImage[]
  asset_pack?: AssetPack
  parent_intent_id?: string
  fork_reason?: string
  variant_count?: number  // 变体数量（默认 2，最多 4）
}

export interface CreateIntentResponse {
  message: string
  data: {
    intent_id: string
    variants: StructuredIntent[]
  } | {
    type: 'chat'
    reply: string
    classification: {
      type: string
      confidence: number
      reason: string
    }
  } | {
    type: 'question'
    answer: string
    classification: {
      type: string
      confidence: number
      reason: string
    }
  }
}

export interface UpdateDimensionRequest {
  dimension_name: string
  field_updates: Record<string, any>
}

export interface SynthesizeRequest {
  intent_id: string
  variant_index: number
  target_engine?: 'auto' | 'sdxl' | 'flux' | 'nano_banana' | 'cloud_image' | 'anima'
}

export interface CloudParam {
  value: any
  label: string
  label_cn: string
  type: 'textarea' | 'select' | 'number' | 'image' | 'image_array'
  options?: string[]
  min?: number
  max?: number
  required?: boolean
}

export interface GenerationPlan {
  plan_id?: string
  intent_id?: string
  created_at?: string
  updated_at?: string
  primary_stage: {
    engine: string
    template_id: string
    params: Record<string, any>
    segmented_tags?: import('./plan').SegmentedTags
    prompt_preview: {
      positive: string
      negative: string
    }
  }
  refinement_suggestions: any[]
  decision_log?: Record<string, unknown>
}

/**
 * 类型守卫：判断 CreateIntentResponse.data 是否为意图变体数据（含 intent_id / variants）
 */
export function isIntentResponseData(
  data: CreateIntentResponse['data']
): data is { intent_id: string; variants: StructuredIntent[] } {
  return 'intent_id' in data
}

/**
 * 创建新的意图（Harvest + Expand + Ideation）
 */
export async function createIntent(request: CreateIntentRequest, signal?: AbortSignal): Promise<CreateIntentResponse> {
  console.log('🌐 [API] 发送 createIntent 请求', request)

  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), 180000) // 180秒超时（三阶段管线：Expand+Ideation+变体Expand）

  try {
    const response = await post<CreateIntentResponse>('/api/copilot/intent/create', request, {
      signal: signal || controller.signal
    })

    clearTimeout(timeoutId)
    console.log('🌐 [API] 解析响应成功', response)
    return response
  } catch (error) {
    clearTimeout(timeoutId)
    console.error('🌐 [API] 请求失败', error)
    throw error
  }
}

/**
 * 获取意图详情
 */
export async function getIntent(intentId: string, variantIndex: number = 0): Promise<StructuredIntent> {
  const result = await get<any>(`/api/copilot/intent/${intentId}?variant_index=${variantIndex}`)
  return result.data
}

/**
 * 更新意图的某个维度（Clarify）
 */
export async function updateDimension(
  intentId: string,
  variantIndex: number,
  request: UpdateDimensionRequest
): Promise<StructuredIntent> {
  const result = await put<any>(`/api/copilot/intent/${intentId}/dimension`, {
    variant_index: variantIndex,
    ...request
  })
  return result.data
}

/**
 * 合成生成计划（Synthesize）
 */
export async function synthesize(
  intentId: string,
  targetEngine: string = 'auto',
  templateId?: string,
  signal?: AbortSignal
): Promise<GenerationPlan> {
  const result = await post<any>(`/api/copilot/intent/${intentId}/synthesize`, {
    target_engine: targetEngine,
    template_id: templateId
  }, { signal })
  return result.data.generation_plan
}

/**
 * 列出会话的所有意图
 */
export async function listIntents(sessionId: string): Promise<StructuredIntent[]> {
  const result = await get<any>(`/api/copilot/intent/list?session_id=${sessionId}`)
  return result.data
}

/**
 * 删除意图
 */
export async function deleteIntent(intentId: string): Promise<void> {
  await del(`/api/copilot/intent/${intentId}`)
}

/**
 * 手动创建意图（跳过发散）
 */
export async function createIntentFromManual(data: {
  session_id: string
  dimensions: Record<string, any>
  asset_pack: AssetPack
  base_image?: BaseImage
  mask_image?: MaskImage
  reference_images?: ReferenceImage[]
}): Promise<CreateIntentResponse> {
  return post<CreateIntentResponse>('/api/copilot/intent/create-from-manual', data)
}

/**
 * 解析 SDXL 提示词为意图
 */
export async function parseSDXLPrompt(data: {
  session_id: string
  positive_prompt: string
  negative_prompt: string
  asset_pack: AssetPack
}): Promise<CreateIntentResponse> {
  return post<CreateIntentResponse>('/api/copilot/intent/parse-sdxl', data)
}

/**
 * 手动更新维度字段
 */
export async function updateDimensionManually(data: {
  intent_id: string
  dimension: string
  field: string
  value: any
}): Promise<{ updated_intent: StructuredIntent }> {
  const result = await patch<any>(`/api/copilot/intent/${data.intent_id}/dimension/${data.dimension}`, {
    values_patch: { [data.field]: data.value }
  })
  return result.data
}

/**
 * LLM 重算维度
 */
export async function llmRefineDimension(data: {
  intent_id: string
  dimension: string
  user_request: string
}): Promise<{
  updated_intent: StructuredIntent
  diff: Array<{ field: string; old_value: any; new_value: any }>
  reasoning: string
}> {
  const result = await post<any>(`/api/copilot/intent/${data.intent_id}/dimension/${data.dimension}/llm_refine`, {
    user_request: data.user_request
  })
  return result.data
}

/**
 * 添加精确图钉
 */
export async function addPrecisionPinAPI(data: {
  intent_id: string
  dimension: string
  pin_text: string
}): Promise<{ updated_intent: StructuredIntent }> {
  const result = await patch<any>(`/api/copilot/intent/${data.intent_id}/dimension/${data.dimension}`, {
    precision_pins: [data.pin_text]
  })
  return result.data
}

/**
 * 获取某个 intent 的所有变体
 */
export async function getVariants(intentId: string): Promise<StructuredIntent[]> {
  try {
    const result = await get<any>(`/api/copilot/intent/${intentId}/variants`)
    return result.data.variants
  } catch (error: any) {
    // 如果是 404，说明 intent 已被删除，清理本地缓存
    if (error.status === 404) {
      localStorage.removeItem('copilot_current_intent_id')
      localStorage.removeItem('copilot_selected_variant_index')
      const keys = Object.keys(localStorage)
      keys.forEach(key => {
        if (key.startsWith('copilot_intent_') || key.startsWith('copilot_variant_')) {
          localStorage.removeItem(key)
        }
      })
    }
    throw error
  }
}

export async function selectVariant(
  intentId: string,
  variantIndex: number
): Promise<{ intent: StructuredIntent; selected_variant_intent_id: string; status: string }> {
  const result = await post<any>(`/api/copilot/intent/${intentId}/select_variant`, { variant_index: variantIndex })
  return result.data
}

/**
 * 从全景叙事重新提纯八维 JSON（画师修改了全景叙事）
 * v3 扩展：支持指令模式（instruction 字段）
 */
export async function refineFromNarrative(
  intentId: string,
  modifiedNarrativeCn: string,
  options?: {
    instruction?: string
    originalNarrativeCn?: string
    llmId?: number
  }
): Promise<StructuredIntent> {
  const body: Record<string, unknown> = {}

  if (options?.instruction) {
    body.instruction = options.instruction
    body.original_narrative_cn = options.originalNarrativeCn || modifiedNarrativeCn
  } else {
    body.modified_narrative_cn = modifiedNarrativeCn
  }

  if (options?.llmId) body.llm_id = options.llmId

  const result = await post<any>(`/api/copilot/intent/${intentId}/refine-from-narrative`, body)
  return result.data.updated_intent
}

/**
 * 从维度字段编辑重新合成全景叙事（画师修改了某个维度字段）
 */
export async function refineFromDimension(
  intentId: string,
  dimensionKey: string,
  newValues: any,
  llmId?: number
): Promise<StructuredIntent> {
  const result = await post<any>(`/api/copilot/intent/${intentId}/refine-from-dimension`, {
    edited_field: dimensionKey,
    edited_value: newValues,
    llm_id: llmId
  })
  return result.data.updated_intent
}

// ============================================
// ParamAdvisor 类型与 API
// ============================================

export interface ParamSuggestion {
  param: string
  param_cn: string
  node_id: string
  node_type: string
  current_value: any
  suggested_value: any
  reason_cn: string
  reason_en: string
  confidence: 'high' | 'medium' | 'low'
  impact_level: 'major' | 'medium' | 'minor'
  source: string
  range_hint?: { min: any; max: any; step?: any }
}

export interface WorkflowFitAssessment {
  fit_score: number
  note_cn: string
  note_en: string
}

export interface ParamsSkillOutput {
  suggestions: ParamSuggestion[]
  overall_summary_cn: string
  overall_summary_en: string
  workflow_fit_assessment: WorkflowFitAssessment
  reasoning: string
}

/**
 * LLM 智能参数建议（进入 Step5 时调用）
 */
export async function suggestParams(
  intentId: string,
  targetEngine: string,
  positivePrompt: string,
  negativePrompt: string,
  segmentedTags?: any,
  signal?: AbortSignal
): Promise<ParamsSkillOutput> {
  const result = await post<any>(`/api/copilot/intent/${intentId}/suggest-params`, {
    target_engine: targetEngine,
    positive_prompt: positivePrompt,
    negative_prompt: negativePrompt,
    segmented_tags: segmentedTags
  }, { signal })
  return result.data.param_suggestions
}

/**
 * 云端引擎参数建议（stub — 后续接入 LLM）
 */
export async function suggestCloudParams(
  intentId: string,
  positivePrompt: string,
  cloudParams: Record<string, any>,
  signal?: AbortSignal
): Promise<ParamsSkillOutput> {
  const result = await post<any>(`/api/copilot/intent/${intentId}/suggest-params`, {
    target_engine: 'cloud_image',
    positive_prompt: positivePrompt,
    negative_prompt: '',
    cloud_params: cloudParams
  }, { signal })
  return result.data.param_suggestions
}

// ============================================
// IR (VisualBlueprintIR) 会话级 API — v4.0 意图编辑器
// ============================================

export interface IrDimensionUpdate {
  key: string
  cn: string
  en?: string
}

/**
 * 获取会话的当前 IR
 */
export async function getSessionIr(sessionId: string): Promise<any> {
  const result = await get<any>(`/api/copilot/sessions/${sessionId}/ir`)
  return result.data
}

/**
 * 更新 IR 单个维度叙事
 */
export async function updateIrDimension(
  sessionId: string,
  dimKey: string,
  cn: string,
  en?: string
): Promise<any> {
  const result = await patch<any>(`/api/copilot/sessions/${sessionId}/ir/dimension`, {
    key: dimKey,
    cn,
    ...(en !== undefined ? { en } : {}),
  })
  return result.data
}

/**
 * 批量更新 IR 维度叙事 (flush pending edits)
 */
export async function flushIrDimensions(
  sessionId: string,
  dimensions: Record<string, string>
): Promise<any> {
  const result = await put<any>(`/api/copilot/sessions/${sessionId}/ir/dimensions`, {
    dimensions,
  })
  return result.data
}
