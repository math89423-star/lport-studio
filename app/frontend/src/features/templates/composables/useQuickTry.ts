// features/templates/composables/useQuickTry.ts
import { ref } from 'vue'
import type { QuickTryFormData, QuickTryResult } from '../types'
import { get, post } from '@/utils/request'

export function useQuickTry() {
  const isDrawerOpen = ref(false)
  const currentTemplate = ref<string | null>(null)
  const formData = ref<Record<string, any>>({})
  const result = ref<QuickTryResult | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  // 打开快速试用抽屉
  const openQuickTry = (templateId: string, defaultParams?: Record<string, any>) => {
    currentTemplate.value = templateId
    formData.value = defaultParams || {}
    result.value = null
    error.value = null
    isDrawerOpen.value = true
  }

  // 关闭抽屉
  const closeQuickTry = () => {
    isDrawerOpen.value = false
    currentTemplate.value = null
    formData.value = {}
    result.value = null
    error.value = null
  }

  // 提交快速试用
  const submitQuickTry = async () => {
    if (!currentTemplate.value) return

    loading.value = true
    error.value = null

    try {
      const payload: QuickTryFormData = {
        templateId: currentTemplate.value,
        params: formData.value
      }

      const data = await post<any>('/api/templates/quick-try/', payload)
      result.value = { taskId: data.task_id, status: 'pending' }

      // 开始轮询任务状态
      pollTaskStatus(data.task_id)
    } catch (err) {
      error.value = err instanceof Error ? err.message : 'Unknown error'
      console.error('Quick try failed:', err)
    } finally {
      loading.value = false
    }
  }

  // 轮询任务状态
  const pollTaskStatus = async (taskId: string) => {
    const maxAttempts = 60 // 最多轮询 60 次（5 分钟）
    let attempts = 0

    const poll = async () => {
      if (attempts >= maxAttempts) {
        error.value = 'Task timeout'
        return
      }

      try {
        const data = await get<any>(`/api/tasks/${taskId}/status/`)

        if (result.value) {
          result.value.status = data.status

          if (data.status === 'completed') {
            result.value.imageUrl = data.image_url
          } else if (data.status === 'failed') {
            result.value.error = data.error
            error.value = data.error
          } else {
            // 继续轮询
            attempts++
            setTimeout(poll, 5000) // 每 5 秒轮询一次
          }
        }
      } catch (err) {
        console.error('Failed to poll task status:', err)
        error.value = 'Failed to check task status'
      }
    }

    poll()
  }

  // 更新表单数据
  const updateFormData = (key: string, value: any) => {
    formData.value[key] = value
  }

  return {
    isDrawerOpen,
    currentTemplate,
    formData,
    result,
    loading,
    error,
    openQuickTry,
    closeQuickTry,
    submitQuickTry,
    updateFormData
  }
}
