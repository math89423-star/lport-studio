// app/frontend/src/features/pipeline/composables/useParamPresets.ts
import { ref, computed } from 'vue'
import axios from 'axios'
import { uploadToCloud } from '@/utils/cloudStorage'

export interface ParamPreset {
  id: string
  param_schema_id: string
  template_id?: string
  name: string
  description?: string
  params_data: Record<string, any>
  is_default: boolean
  usage_count: number
  thumbnail_url?: string
  tags: string[]
  created_at: string
  updated_at: string
}

export function useParamPresets(paramSchemaId: string, templateId?: string) {
  const presets = ref<ParamPreset[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const selectedPresetId = ref<string | null>(null)
  const compatibilityWarning = ref<string | null>(null)

  const effectiveSchemaId = computed(() => paramSchemaId || '')
  const effectiveTemplateId = computed(() => (!paramSchemaId && templateId) ? templateId : undefined)

  const defaultPreset = computed(() =>
    presets.value.find(p => p.is_default)
  )

  const selectedPreset = computed(() =>
    presets.value.find(p => p.id === selectedPresetId.value)
  )

  function _buildQueryParams(schemaId?: string): string {
    if (schemaId) {
      return `param_schema_id=${encodeURIComponent(schemaId)}`
    }
    if (paramSchemaId) {
      return `param_schema_id=${encodeURIComponent(paramSchemaId)}`
    }
    if (templateId) {
      return `template_id=${encodeURIComponent(templateId)}`
    }
    return ''
  }

  async function loadPresets(schemaId?: string) {
    loading.value = true
    error.value = null
    try {
      const qs = _buildQueryParams(schemaId)
      if (!qs) { loading.value = false; return }
      const res = await axios.get(`/api/presets?${qs}`)
      presets.value = res.data.data

      // 自动选中默认预设
      if (defaultPreset.value && !selectedPresetId.value) {
        selectedPresetId.value = defaultPreset.value.id
      }
    } catch (e: any) {
      error.value = e.response?.data?.error || e.message
      console.error('加载预设失败:', e)
    } finally {
      loading.value = false
    }
  }

  async function savePreset(
    name: string,
    paramsData: Record<string, any>,
    options: {
      description?: string
      thumbnailUrl?: string
      tags?: string[]
      isDefault?: boolean
    } = {}
  ) {
    try {
      const body: any = {
        name,
        params_data: paramsData,
        description: options.description,
        thumbnail_url: options.thumbnailUrl,
        tags: options.tags || [],
        is_default: options.isDefault || false
      }
      if (paramSchemaId) {
        body.param_schema_id = paramSchemaId
      } else if (templateId) {
        body.template_id = templateId
      }
      const res = await axios.post('/api/presets', body)
      await loadPresets()
      compatibilityWarning.value = null
      return res.data.data
    } catch (e: any) {
      // 检查版本兼容性错误
      if (e.response?.status === 400 && e.response?.data?.error?.includes('参数')) {
        compatibilityWarning.value = '参数单已更新，部分字段不匹配。请检查参数是否有效。'
        error.value = compatibilityWarning.value
      } else {
        error.value = e.response?.data?.error || e.message
      }
      throw e
    }
  }

  async function updatePreset(
    presetId: string,
    updates: {
      name?: string
      description?: string
      paramsData?: Record<string, any>
      thumbnailUrl?: string
      tags?: string[]
      isDefault?: boolean
    }
  ) {
    try {
      const payload: any = {}
      if (updates.name !== undefined) payload.name = updates.name
      if (updates.description !== undefined) payload.description = updates.description
      if (updates.paramsData !== undefined) payload.params_data = updates.paramsData
      if (updates.thumbnailUrl !== undefined) payload.thumbnail_url = updates.thumbnailUrl
      if (updates.tags !== undefined) payload.tags = updates.tags
      if (updates.isDefault !== undefined) payload.is_default = updates.isDefault

      const res = await axios.put(`/api/presets/${presetId}`, payload)
      await loadPresets()
      return res.data.data
    } catch (e: any) {
      error.value = e.response?.data?.error || e.message
      throw e
    }
  }

  async function deletePreset(presetId: string) {
    try {
      await axios.delete(`/api/presets/${presetId}`)
      await loadPresets()
    } catch (e: any) {
      error.value = e.response?.data?.error || e.message
      throw e
    }
  }

  async function setDefault(presetId: string) {
    try {
      await axios.post(`/api/presets/${presetId}/set-default`)
      await loadPresets()
    } catch (e: any) {
      error.value = e.response?.data?.error || e.message
      throw e
    }
  }

  function exportPreset(presetId: string) {
    window.open(`/api/presets/${presetId}/export`, '_blank')
  }

  async function importPreset(file: File) {
    try {
      const text = await file.text()
      const json = JSON.parse(text)

      const body: any = { preset_json: json }
      if (paramSchemaId) {
        body.param_schema_id = paramSchemaId
      } else if (templateId) {
        body.template_id = templateId
      }
      await axios.post('/api/presets/import', body)
      await loadPresets()
    } catch (e: any) {
      error.value = e.response?.data?.error || e.message
      throw e
    }
  }

  async function uploadThumbnail(file: File): Promise<string> {
    try {
      const result = await uploadToCloud({
        file,
        folder: 'preset-thumbnails',
        onProgress: (percent) => {
          console.log(`上传进度: ${percent}%`)
        }
      })
      return result.url
    } catch (e) {
      console.error('上传缩略图失败:', e)
      // 降级到本地 URL
      return URL.createObjectURL(file)
    }
  }

  return {
    presets,
    loading,
    error,
    selectedPresetId,
    selectedPreset,
    defaultPreset,
    compatibilityWarning,
    loadPresets,
    savePreset,
    updatePreset,
    deletePreset,
    setDefault,
    exportPreset,
    importPreset,
    uploadThumbnail
  }
}
