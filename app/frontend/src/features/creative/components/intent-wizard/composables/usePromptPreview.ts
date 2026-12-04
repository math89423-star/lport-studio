// composables/usePromptPreview.ts
import { ref } from 'vue'
import { synthesize, suggestParams, suggestCloudParams } from '@/core/api/copilot'
import type { StructuredIntent, ParamsSkillOutput } from '@/core/api/copilot'

export interface PromptPreviewData {
  positive: string
  negative: string
  translator_used: string
}

export interface PromptPreviewMeta {
  engine: string
  model: string
  aspect: string
}

export type SegmentedTagsData = Record<string, any> | null

export interface CloudParamsData {
  [key: string]: {
    value: any
    label: string
    label_cn: string
    type: 'textarea' | 'select' | 'number'
    options?: string[]
    min?: number
    max?: number
    required?: boolean
  }
}

const ENGINEERING_PARAMS = new Set([
  'cfg_scale', 'steps', 'sampler', 'scheduler', 'seed',
  'width', 'height', 'denoise', 'clip_skip', 'batch_size',
])

// 默认云端参数结构（基于 VectorEngine gpt-image-2 API）
// 必须与后端 synthesizer.py 中的结构完全一致
function getDefaultCloudParams(): CloudParamsData {
  return {
    prompt: {
      value: '',
      label: 'Prompt',
      label_cn: '图像描述',
      type: 'textarea',
      required: true
    },
    size: {
      value: '1024x1024',
      label: 'Size',
      label_cn: '图片尺寸',
      type: 'select',
      options: [
        '1024x1024',
        '1536x1024',
        '1024x1536',
        '2048x2048',
        '2048x1152',
        '3840x2160',
        '2160x3840',
        'auto'
      ]
    },
    quality: {
      value: 'medium',
      label: 'Quality',
      label_cn: '画质',
      type: 'select',
      options: ['low', 'medium', 'high', 'auto']
    },
    format: {
      value: 'png',
      label: 'Format',
      label_cn: '图片格式',
      type: 'select',
      options: ['png', 'jpeg', 'webp']
    },
    n: {
      value: 1,
      label: 'Count',
      label_cn: '生成数量',
      type: 'number',
      min: 1,
      max: 10
    }
  }
}

export function usePromptPreview() {
  const loading = ref(false)
  const error = ref<string | null>(null)
  const promptData = ref<PromptPreviewData | null>(null)
  const previewParams = ref<Record<string, any>>({})
  const previewMeta = ref<PromptPreviewMeta | null>(null)
  const segmentedTags = ref<SegmentedTagsData>(null)
  const synthesizedTemplateId = ref<string | null>(null)
  const synthesizedFullParams = ref<Record<string, any>>({})
  const cloudParams = ref<CloudParamsData | null>(null)

  let abortController: AbortController | null = null

  // 缓存机制
  const cache = ref<Map<string, {
    prompt: PromptPreviewData
    params: Record<string, any>
    meta: PromptPreviewMeta | null
    tags: SegmentedTagsData
    templateId: string | null
    fullParams: Record<string, any>
    narrativeHash: string
  }>>(new Map())

  // 生成叙事哈希
  function getNarrativeHash(variant: StructuredIntent): string {
    return variant.panoramic_narrative_cn || ''
  }

  // 加载提示词预览
  async function loadPreview(
    variant: StructuredIntent,
    targetEngine: string = 'auto'
  ) {
    const cacheKey = `${variant.intent_id}_${targetEngine}`
    const narrativeHash = getNarrativeHash(variant)

    // 检查缓存
    const cached = cache.value.get(cacheKey)
    if (cached && cached.narrativeHash === narrativeHash) {
      promptData.value = cached.prompt
      previewParams.value = cached.params
      previewMeta.value = cached.meta
      segmentedTags.value = cached.tags
      synthesizedTemplateId.value = cached.templateId
      synthesizedFullParams.value = cached.fullParams
      error.value = null
      return
    }

    // 重新加载
    if (abortController) {
      abortController.abort()
    }
    abortController = new AbortController()

    loading.value = true
    error.value = null
    promptData.value = null
    previewParams.value = {}
    previewMeta.value = null
    segmentedTags.value = null

    try {
      const plan = await synthesize(variant.intent_id, targetEngine, undefined, abortController.signal)

      promptData.value = {
        positive: plan.primary_stage.prompt_preview.positive,
        negative: plan.primary_stage.prompt_preview.negative,
        translator_used: (plan.decision_log as any)?.translator_used || 'unknown'
      }

      // 保存工程参数（白名单过滤，排除 prompt 文本等非工程参数）
      const raw = plan.primary_stage.params || {}
      previewParams.value = Object.fromEntries(
        Object.entries(raw).filter(([k]) => ENGINEERING_PARAMS.has(k))
      )

      // 保存 segmented_tags（八维度标签数据，供 Step4 展示）
      const st = plan.primary_stage.segmented_tags as any
      segmentedTags.value = st || null

      if (st) {
        previewMeta.value = {
          engine: st.engine_family || '',
          model: st.model_family || '',
          aspect: st.aspect_ratio || ''
        }
      }

      synthesizedTemplateId.value = plan.primary_stage.template_id || null
      synthesizedFullParams.value = plan.primary_stage.params || {}

      // 保存云端参数（如果是 cloud_image 引擎）
      if (targetEngine === 'cloud_image') {
        const backendCloudParams = (plan.primary_stage as any).cloud_params
        if (backendCloudParams && Object.keys(backendCloudParams).length > 0) {
          cloudParams.value = backendCloudParams
          console.log('[usePromptPreview] 使用后端返回的 cloud_params:', backendCloudParams)
        } else {
          cloudParams.value = getDefaultCloudParams()
          console.warn('[usePromptPreview] 后端未返回 cloud_params，使用默认值')
        }
      } else {
        cloudParams.value = null
      }

      // 更新缓存
      cache.value.set(cacheKey, {
        prompt: promptData.value,
        params: previewParams.value,
        meta: previewMeta.value,
        tags: segmentedTags.value,
        templateId: synthesizedTemplateId.value,
        fullParams: synthesizedFullParams.value,
        narrativeHash
      })

    } catch (err: any) {
      if (err.name === 'AbortError') {
        error.value = null
        return
      }
      console.error('Stage 2 预览失败:', err)
      error.value = err.message || '预览失败'
      promptData.value = {
        positive: '',
        negative: '',
        translator_used: 'frontend_fallback'
      }
    } finally {
      loading.value = false
      abortController = null
    }
  }

  function cancelPreview() {
    if (abortController) {
      abortController.abort()
      abortController = null
    }
    loading.value = false
    error.value = null
  }

  // ============================================
  // ParamAdvisor 参数建议
  // ============================================
  const paramSuggestions = ref<ParamsSkillOutput | null>(null)
  const suggestionsLoading = ref(false)
  const suggestionsError = ref<string | null>(null)
  let suggestionsAbort: AbortController | null = null

  async function loadParamSuggestions(
    intentId: string,
    targetEngine: string,
    positive: string,
    negative: string,
    tags?: any
  ) {
    if (suggestionsAbort) {
      suggestionsAbort.abort()
    }
    suggestionsAbort = new AbortController()

    suggestionsLoading.value = true
    suggestionsError.value = null
    paramSuggestions.value = null

    try {
      const result = await suggestParams(
        intentId, targetEngine, positive, negative, tags, suggestionsAbort.signal
      )
      paramSuggestions.value = result
    } catch (err: any) {
      if (err.name === 'AbortError') {
        suggestionsError.value = null
        return
      }
      console.error('参数建议失败:', err)
      suggestionsError.value = err.message || '参数建议失败'
    } finally {
      suggestionsLoading.value = false
      suggestionsAbort = null
    }
  }

  function cancelSuggestions() {
    if (suggestionsAbort) {
      suggestionsAbort.abort()
      suggestionsAbort = null
    }
    suggestionsLoading.value = false
    suggestionsError.value = null
  }

  // ============================================
  // 云端引擎参数建议（stub）
  // ============================================
  const cloudSuggestions = ref<ParamsSkillOutput | null>(null)
  const cloudSuggestionsLoading = ref(false)
  const cloudSuggestionsError = ref<string | null>(null)
  let cloudSuggestionsAbort: AbortController | null = null

  async function loadCloudParamSuggestions(
    intentId: string,
    positive: string,
    currentCloudParams: Record<string, any>
  ) {
    if (cloudSuggestionsAbort) cloudSuggestionsAbort.abort()
    cloudSuggestionsAbort = new AbortController()

    cloudSuggestionsLoading.value = true
    cloudSuggestionsError.value = null
    cloudSuggestions.value = null

    try {
      const result = await suggestCloudParams(
        intentId, positive, currentCloudParams, cloudSuggestionsAbort.signal
      )
      cloudSuggestions.value = result
    } catch (err: any) {
      if (err.name === 'AbortError') {
        cloudSuggestionsError.value = null
        return
      }
      console.error('云端参数建议失败:', err)
      cloudSuggestionsError.value = err.message || '云端参数建议失败'
    } finally {
      cloudSuggestionsLoading.value = false
      cloudSuggestionsAbort = null
    }
  }

  function cancelCloudSuggestions() {
    if (cloudSuggestionsAbort) {
      cloudSuggestionsAbort.abort()
      cloudSuggestionsAbort = null
    }
    cloudSuggestionsLoading.value = false
    cloudSuggestionsError.value = null
  }

  // 清除缓存
  function clearCache() {
    cache.value.clear()
  }

  return {
    loading,
    error,
    promptData,
    previewParams,
    previewMeta,
    segmentedTags,
    synthesizedTemplateId,
    synthesizedFullParams,
    cloudParams,
    loadPreview,
    cancelPreview,
    clearCache,
    paramSuggestions,
    suggestionsLoading,
    suggestionsError,
    loadParamSuggestions,
    cancelSuggestions,
    cloudSuggestions,
    cloudSuggestionsLoading,
    cloudSuggestionsError,
    loadCloudParamSuggestions,
    cancelCloudSuggestions
  }
}
