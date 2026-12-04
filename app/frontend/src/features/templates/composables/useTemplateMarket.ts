// features/templates/composables/useTemplateMarket.ts
import { ref, computed, watch } from 'vue'
import type { TemplateCard, TemplateFilters, GroupStats } from '../types'
import { get, post, put, del, patch } from '@/utils/request'

export function useTemplateMarket() {
  const templates = ref<TemplateCard[]>([])
  const groupStats = ref<GroupStats>({})
  const filters = ref<TemplateFilters>({
    engineScope: undefined,
    mediaType: 'image',
    sortBy: 'popular'
  })
  const loading = ref(false)
  const error = ref<string | null>(null)

  // 切换 mediaType 时重置 taskType
  watch(() => filters.value.mediaType, () => {
    filters.value.taskType = undefined
  })

  const fetchTemplates = async () => {
    loading.value = true
    error.value = null

    try {
      const data = await get<any>('/api/templates/?view=marketplace')
      templates.value = data.templates || []
      groupStats.value = data.groupStats || {}
    } catch (err) {
      error.value = err instanceof Error ? err.message : 'Unknown error'
      console.error('Failed to fetch templates:', err)
    } finally {
      loading.value = false
    }
  }

  const filteredTemplates = computed(() => {
    let result = [...templates.value]

    if (filters.value.engineScope) {
      result = result.filter(t => t.engineScope === filters.value.engineScope)
    }
    if (filters.value.mediaType) {
      result = result.filter(t => t.mediaType === filters.value.mediaType)
    }
    if (filters.value.taskType) {
      result = result.filter(t => t.taskType === filters.value.taskType)
    }
    if (filters.value.difficulty?.length) {
      result = result.filter(t => filters.value.difficulty!.includes(t.difficulty))
    }
    if (filters.value.minVRAM) {
      result = result.filter(t => t.gpuCompatibility.minVRAM <= filters.value.minVRAM!)
    }
    if (filters.value.tags?.length) {
      result = result.filter(t =>
        filters.value.tags!.some(tag => t.tags.includes(tag))
      )
    }
    if (filters.value.search) {
      const search = filters.value.search.toLowerCase()
      result = result.filter(t =>
        t.name.toLowerCase().includes(search) ||
        t.description.toLowerCase().includes(search) ||
        t.tags.some(tag => tag.toLowerCase().includes(search))
      )
    }

    switch (filters.value.sortBy) {
      case 'popular':
        result.sort((a, b) => b.stats.usageCount - a.stats.usageCount)
        break
      case 'recent':
        result.sort((a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime())
        break
      case 'rating':
        result.sort((a, b) => b.stats.rating - a.stats.rating)
        break
      case 'name':
        result.sort((a, b) => a.name.localeCompare(b.name))
        break
    }

    return result
  })

  const updateFilters = (newFilters: Partial<TemplateFilters>) => {
    filters.value = { ...filters.value, ...newFilters }
  }

  const resetFilters = () => {
    filters.value = { engineScope: undefined, mediaType: 'image', sortBy: 'popular' }
  }

  const toggleFavorite = async (templateId: string) => {
    try {
      const template = templates.value.find(t => t.id === templateId)
      if (!template) return

      const data = await post<any>(`/api/templates/${templateId}/favorite/`)
      template.stats.favorites = data.favorites
    } catch (err) {
      console.error('Failed to toggle favorite:', err)
    }
  }

  const rateTemplate = async (templateId: string, rating: number) => {
    try {
      const data = await post<any>(`/api/templates/${templateId}/rate/`, { rating })
      const template = templates.value.find(t => t.id === templateId)
      if (template) {
        template.stats.rating = data.rating
        template.stats.ratingCount = data.ratingCount
      }
    } catch (err) {
      console.error('Failed to rate template:', err)
    }
  }

  const deleteTemplate = async (templateId: string) => {
    try {
      await del(`/api/templates/${templateId}`)
      templates.value = templates.value.filter(t => t.id !== templateId)
    } catch (err) {
      console.error('Failed to delete template:', err)
      throw err
    }
  }

  // ---- 参数面单操作 ----

  const switchParamSchema = async (templateId: string, schemaId: string) => {
    try {
      await post(`/api/templates/${templateId}/param-schemas/${schemaId}/set-default`)
      await fetchTemplates()
    } catch (err) {
      console.error('Failed to switch param schema:', err)
      throw err
    }
  }

  const deleteParamSchema = async (templateId: string, schemaId: string) => {
    try {
      await del(`/api/templates/${templateId}/param-schemas/${schemaId}`)
    } catch (err) {
      console.error('Failed to delete param schema:', err)
      throw err
    }
  }

  // ---- 工作流组件操作 ----

  /** Download helper — 非 JSON fetch（下载 blob），保持原生 fetch */
  const triggerDownload = async (url: string, fallbackName: string) => {
    try {
      const res = await fetch(url)
      if (!res.ok) throw new Error('Download failed')
      const blob = await res.blob()
      const disposition = res.headers.get('Content-Disposition')
      let filename = fallbackName
      if (disposition) {
        const match = disposition.match(/filename\*?=(?:UTF-8''|"?)([^";]+)/)
        if (match) filename = decodeURIComponent(match[1].replace(/"/g, ''))
      }
      const a = document.createElement('a')
      a.href = URL.createObjectURL(blob)
      a.download = filename
      a.style.display = 'none'
      document.body.appendChild(a)
      a.click()
      URL.revokeObjectURL(a.href)
      document.body.removeChild(a)
    } catch (err) {
      console.error('Download failed:', err)
      alert('下载失败')
    }
  }

  const downloadComponent = (templateId: string, component: 'api-workflow' | 'frontend-workflow') => {
    triggerDownload(`/api/templates/${templateId}/download/${component}`, `${component}.json`)
  }

  const downloadParamSchema = (templateId: string, schemaId: string) => {
    triggerDownload(`/api/templates/${templateId}/param-schemas/${schemaId}/download`, 'param_schema.json')
  }

  const replaceApiWorkflow = async (templateId: string, workflow: any) => {
    return put<any>(`/api/templates/${templateId}/api-workflow`, { workflow })
  }

  const replaceFrontendWorkflow = async (templateId: string, workflow: any) => {
    return put<any>(`/api/templates/${templateId}/frontend-workflow`, { workflow })
  }

  const uploadParamSchema = async (templateId: string, schemaJson: any) => {
    return post<any>(`/api/templates/${templateId}/param-schemas/upload`, { schema_json: schemaJson })
  }

  /** 缩略图上传 — FormData 非 JSON，保持原生 fetch */
  const uploadThumbnail = async (templateId: string, file: File) => {
    const formData = new FormData()
    formData.append('thumbnail', file)
    const response = await fetch(`/api/templates/${templateId}/thumbnail`, {
      method: 'POST',
      body: formData
    })
    if (!response.ok) throw new Error('Failed to upload thumbnail')
    return response.json()
  }

  const updateMetadata = async (templateId: string, metadata: Record<string, any>) => {
    return patch<any>(`/api/templates/${templateId}/metadata`, metadata)
  }

  /** 批量将指定 taskType 的模板迁移到新 taskType（用于删除分类时归入"自定义"） */
  const reassignTaskType = async (fromType: string, toType: string) => {
    const affected = templates.value.filter(t => t.taskType === fromType)
    if (affected.length === 0) return 0

    const results = await Promise.allSettled(
      affected.map(t =>
        patch(`/api/templates/${t.id}/metadata`, { task_type: toType })
      )
    )

    // 更新本地 state（patch 成功不抛异常即为成功）
    const successCount = results.filter(r => r.status === 'fulfilled').length
    templates.value.forEach(t => {
      if (t.taskType === fromType) t.taskType = toType
    })

    return successCount
  }

  return {
    templates, groupStats, filters, loading, error, filteredTemplates,
    fetchTemplates, updateFilters, resetFilters,
    toggleFavorite, rateTemplate, deleteTemplate,
    switchParamSchema, deleteParamSchema,
    downloadComponent, downloadParamSchema,
    replaceApiWorkflow, replaceFrontendWorkflow,
    uploadParamSchema, uploadThumbnail,
    updateMetadata, reassignTaskType
  }
}
