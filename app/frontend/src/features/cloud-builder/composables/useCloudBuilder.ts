import { ref, computed, watch } from 'vue'
import axios from 'axios'
import { useRouter } from 'vue-router'
import type { MediaType, TaskType, ExposedParam } from '@/features/templates/types'

export type CloudBuilderStep = 'info' | 'params' | 'preview'
export type CloudProvider = 'gpt_image' | 'flux' | 'gemini' | 'custom'

// gpt_image 内置 key（自定义字段不允许同名）
const GPT_IMAGE_BUILTIN_KEYS = new Set([
  'prompt', 'size', 'quality', 'format', 'n', 'background', 'moderation',
  'reference_images', 'mask_image', 'model'
])
const FLUX_BUILTIN_KEYS = new Set([
  'input_image', 'prompt', 'aspect_ratio', 'guidance', 'num_inference_steps',
  'go_fast', 'output_format', 'output_quality'
])

export function useCloudBuilder() {
  const router = useRouter()

  const currentStep = ref<CloudBuilderStep>('info')
  const templateId = ref<string>('')
  const templateName = ref('')
  const templateDescription = ref('')
  const templateTags = ref<string[]>([])
  const provider = ref<CloudProvider>('gpt_image')
  const mediaType = ref<MediaType>('image')
  const taskType = ref<TaskType>('txt2img')
  const exposedParams = ref<ExposedParam[]>([])
  const loading = ref(false)
  const error = ref('')

  const visibleParams = computed(() => exposedParams.value.filter(p => !p.hidden))
  const hiddenParams = computed(() => exposedParams.value.filter(p => p.hidden))
  const canProceedInfo = computed(() => templateName.value.trim().length > 0)
  const canProceedParams = computed(() => visibleParams.value.length > 0)
  const isEditMode = computed(() => !!templateId.value)

  const builtinKeys = computed(() =>
    provider.value === 'flux' ? FLUX_BUILTIN_KEYS : GPT_IMAGE_BUILTIN_KEYS
  )

  async function loadExistingTemplate(id: string) {
    loading.value = true
    try {
      const res = await axios.get(`/api/templates/${id}`)
      const template = res.data.data

      templateId.value = id
      templateName.value = template.name
      templateDescription.value = template.description || ''
      templateTags.value = template.tags || []
      mediaType.value = template.media_type || 'image'
      taskType.value = template.task_type || 'txt2img'
      provider.value = (template.model_family || 'gpt_image') as CloudProvider

      // 加载默认参数单的参数
      const defaultSchema = template.param_schemas?.find((s: any) => s.is_default)
      if (defaultSchema) {
        const schemaRes = await axios.get(`/api/templates/${id}/param-schemas/${defaultSchema.id}`)
        const schemaData = schemaRes.data.data
        // 参数单使用 fields 字段，需要转换为 exposedParams 格式
        exposedParams.value = schemaData.fields || []
        if (schemaData.provider) {
          provider.value = schemaData.provider as CloudProvider
        }
      } else {
        // 如果没有参数单，加载默认参数
        await fetchDefaultParams()
      }
    } catch (e: any) {
      error.value = e.response?.data?.error || '加载模板失败'
    } finally {
      loading.value = false
    }
  }

  async function fetchDefaultParams() {
    loading.value = true
    try {
      const res = await axios.get('/api/templates/cloud/default-params', {
        params: { provider: provider.value, task_type: taskType.value }
      })
      exposedParams.value = res.data.data
    } catch (e: any) {
      error.value = e.response?.data?.error || '获取默认参数失败'
    } finally {
      loading.value = false
    }
  }

  // taskType 或 provider 变化时重新拉取对应预置参数
  watch([taskType, provider], () => {
    if (!isEditMode.value) {
      fetchDefaultParams()
    }
  })

  function toggleParamVisibility(key: string) {
    const param = exposedParams.value.find(p => p.key === key)
    if (param) param.hidden = !param.hidden
  }

  function updateParam(key: string, updates: Partial<ExposedParam>) {
    const param = exposedParams.value.find(p => p.key === key)
    if (param) Object.assign(param, updates)
  }

  function addCustomParam() {
    const idx = exposedParams.value.filter(p => p.key.startsWith('custom_')).length + 1
    exposedParams.value.push({
      key: `custom_${idx}`,
      label: `自定义参数 ${idx}`,
      type: 'text',
      default: '',
      hidden: false,
      inject: [],
      value_type: 'str',
    })
  }

  function removeCustomParam(key: string) {
    if (builtinKeys.value.has(key)) return
    exposedParams.value = exposedParams.value.filter(p => p.key !== key)
  }

  function isBuiltin(key: string) {
    return builtinKeys.value.has(key)
  }

  function goNext() {
    if (currentStep.value === 'info') currentStep.value = 'params'
    else if (currentStep.value === 'params') currentStep.value = 'preview'
  }

  function goBack() {
    if (currentStep.value === 'params') currentStep.value = 'info'
    else if (currentStep.value === 'preview') currentStep.value = 'params'
  }

  async function publishCloudTemplate() {
    loading.value = true
    error.value = ''
    try {
      const payload = {
        name: templateName.value.trim(),
        description: templateDescription.value,
        tags: templateTags.value,
        provider: provider.value,
        media_type: mediaType.value,
        task_type: taskType.value,
        exposed_params: exposedParams.value,
      }
      if (isEditMode.value) {
        const res = await axios.put(`/api/templates/cloud/${templateId.value}`, payload)
        if (res.data.message === 'success') {
          router.push({ name: 'Templates' })
        }
      } else {
        const res = await axios.post('/api/templates/cloud', payload)
        if (res.data.message === 'success') {
          router.push({ name: 'Templates' })
        }
      }
    } catch (e: any) {
      error.value = e.response?.data?.error || (isEditMode.value ? '更新失败' : '发布失败')
    } finally {
      loading.value = false
    }
  }

  return {
    currentStep,
    templateId,
    templateName,
    templateDescription,
    templateTags,
    provider,
    mediaType,
    taskType,
    exposedParams,
    visibleParams,
    hiddenParams,
    loading,
    error,
    canProceedInfo,
    canProceedParams,
    isEditMode,
    loadExistingTemplate,
    fetchDefaultParams,
    toggleParamVisibility,
    updateParam,
    addCustomParam,
    removeCustomParam,
    isBuiltin,
    goNext,
    goBack,
    publishCloudTemplate,
  }
}
