// features/creative/composables/useTemplateLoader.ts
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'

export interface TemplateParam {
  key: string
  label: string
  type: string
  format?: string
  default: any
  inject: Array<{ node_id: string; field: string; class_type?: string }>
  min?: number
  max?: number
  step?: number
  options?: string[]
  asset_category?: string
  description?: string
  group?: string
  display_order?: number
  slot_index?: number | null
  semantic_role?: string
  confidence?: string
  locked?: boolean
  hidden?: boolean
  required?: boolean
  value_type?: string
  builtin?: boolean
}

export interface TemplateData {
  id: string
  name: string
  description: string
  category: string
  icon: string
  exposed_params: TemplateParam[]
  api_workflow: any
  frontend_workflow: any
  base_workflow?: any
  requires_image: boolean
  min_vram_mb: number
  topological_order?: string[]
  target_engine?: string
  task_type?: string
  param_schemas?: any[]
}

export function useTemplateLoader() {
  const route = useRoute()
  const loading = ref(false)
  const error = ref<string | null>(null)
  const templateData = ref<TemplateData | null>(null)
  const isTemplateMode = ref(false)
  const availableFamilies = ref<string[]>([])
  const loadGeneration = ref(0)

  // 从 URL 加载模板
  async function loadTemplateFromUrl() {
    const templateId = route.query.templateId as string

    if (!templateId) {
      isTemplateMode.value = false
      templateData.value = null
      return
    }

    isTemplateMode.value = true
    loading.value = true
    error.value = null

    try {
      const response = await axios.get(`/api/templates/${templateId}`)

      if (response.data.message === 'success') {
        const template = response.data.data

        // 解析 exposed_params（可能是字符串或对象）
        let exposedParams: TemplateParam[] = []
        if (typeof template.exposed_params === 'string') {
          const parsed = JSON.parse(template.exposed_params)
          // 如果是 {parameters: {...}} 格式，转换为数组
          if (parsed.parameters) {
            exposedParams = Object.entries(parsed.parameters).map(([key, value]: [string, any]) => ({
              key,
              label: value.label || key,
              type: value.type || 'text',
              default: value.default,
              inject: value.inject || [{ node_id: value.node_id, field: value.field }],
              min: value.min,
              max: value.max,
              step: value.step,
              options: value.options,
              asset_category: value.asset_category,
              description: value.description,
              group: value.group,
              display_order: value.display_order,
              slot_index: value.slot_index ?? null
            }))
          } else if (Array.isArray(parsed)) {
            exposedParams = parsed
          }
        } else if (Array.isArray(template.exposed_params)) {
          exposedParams = template.exposed_params
        }

        templateData.value = {
          id: template.id,
          name: template.name,
          description: template.description,
          category: template.category,
          icon: template.icon,
          exposed_params: exposedParams,
          api_workflow: template.api_workflow || template.base_workflow?.api_format || template.base_workflow,
          frontend_workflow: template.frontend_workflow || template.base_workflow?.frontend_format || null,
          requires_image: template.requires_image,
          min_vram_mb: template.min_vram_mb,
          topological_order: template.topological_order || [],
          target_engine: template.target_engine,
          task_type: template.task_type,
          param_schemas: template.param_schemas || template.paramSchemas || [],
        }

        console.log('✅ 模板加载成功:', templateData.value)
      } else {
        throw new Error(response.data.error || 'Failed to load template')
      }
    } catch (err: any) {
      error.value = err.response?.data?.error || err.message || 'Unknown error'
      console.error('❌ 模板加载失败:', err)
      // DB 清空后旧 UUID 失效，清除 localStorage 防止死循环
      const lastId = safeLocalStorage.getItem('last_creative_template')
      if (lastId === templateId || (err.response?.status === 404)) {
        localStorage.removeItem('last_creative_template')
      }
    } finally {
      loading.value = false
    }
  }

  // 监听路由变化
  watch(() => route.query.templateId, () => {
    loadTemplateFromUrl()
  }, { immediate: true })

  // 按 category + 可选 modelFamily 自动加载默认模板
  async function loadDefaultTemplate(category: string, modelFamily?: string) {
    if (route.query.templateId) return

    const gen = ++loadGeneration.value
    loading.value = true
    error.value = null

    try {
      let url = `/api/templates/default/${category}`
      if (modelFamily) url += `?model_family=${modelFamily}`
      const response = await axios.get(url)

      if (gen !== loadGeneration.value) return

      if (response.data.message === 'success') {
        const template = response.data.data

        let exposedParams: TemplateParam[] = []
        if (typeof template.exposed_params === 'string') {
          const parsed = JSON.parse(template.exposed_params)
          if (parsed.parameters) {
            exposedParams = Object.entries(parsed.parameters).map(([key, value]: [string, any]) => ({
              key,
              label: value.label || key,
              type: value.type || 'text',
              default: value.default,
              inject: value.inject || [{ node_id: value.node_id, field: value.field }],
              min: value.min,
              max: value.max,
              step: value.step,
              options: value.options,
              asset_category: value.asset_category,
              description: value.description,
              group: value.group,
              display_order: value.display_order,
              slot_index: value.slot_index ?? null
            }))
          } else if (Array.isArray(parsed)) {
            exposedParams = parsed
          }
        } else if (Array.isArray(template.exposed_params)) {
          exposedParams = template.exposed_params
        }

        templateData.value = {
          id: template.id,
          name: template.name,
          description: template.description,
          category: template.category,
          icon: template.icon,
          exposed_params: exposedParams,
          api_workflow: template.api_workflow || template.base_workflow?.api_format || template.base_workflow,
          frontend_workflow: template.frontend_workflow || template.base_workflow?.frontend_format || null,
          requires_image: template.requires_image,
          min_vram_mb: template.min_vram_mb,
          topological_order: template.topological_order || [],
          target_engine: template.target_engine,
          task_type: template.task_type,
          param_schemas: template.param_schemas || template.paramSchemas || [],
        }

        isTemplateMode.value = true
        console.log('✅ 默认模板加载成功:', templateData.value.name)
      }
    } catch {
      if (gen !== loadGeneration.value) return
      isTemplateMode.value = false
      templateData.value = null
    } finally {
      if (gen === loadGeneration.value) {
        loading.value = false
      }
    }
  }

  // 获取某个 category 下可用的 model_family 列表
  async function fetchAvailableFamilies(category: string) {
    if (!category) {
      availableFamilies.value = []
      return
    }
    try {
      const response = await axios.get(`/api/templates/families/${category}`)
      if (response.data.message === 'success') {
        availableFamilies.value = response.data.data
      } else {
        availableFamilies.value = []
      }
    } catch {
      availableFamilies.value = []
    }
  }

  // 清除模板模式（切换到无真实模板的 tab 时）
  function clearTemplateMode() {
    if (!route.query.templateId) {
      loadGeneration.value++
      isTemplateMode.value = false
      templateData.value = null
    }
  }

  // 生成初始表单值
  function getInitialValues(): Record<string, any> {
    if (!templateData.value) return {}

    const values: Record<string, any> = {}
    templateData.value.exposed_params.forEach(param => {
      values[param.key] = param.default
    })
    return values
  }

  return {
    loading,
    error,
    templateData,
    isTemplateMode,
    availableFamilies,
    loadTemplateFromUrl,
    loadDefaultTemplate,
    fetchAvailableFamilies,
    clearTemplateMode,
    getInitialValues,
    loadGeneration
  }
}
