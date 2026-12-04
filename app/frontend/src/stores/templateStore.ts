// src/stores/templateStore.ts
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { get } from '../utils/request'

export const useTemplateStore = defineStore('template', () => {
  const templates = ref<any[]>([])
  const selectedTemplateId = ref<string | null>(null)
  const isLoading = ref(false)

  // 存储当前正在编辑/运行的表单参数值，供 UI 双向绑定
  const currentParams = ref<Record<string, any>>({})

  // 获取商品目录
  const loadCatalog = async () => {
    isLoading.value = true
    try {
      const res = await get<any>('/api/templates/catalog')
      if (res.message === 'success') {
        templates.value = res.data
        // 默认选中第一个
        if (templates.value.length > 0 && !selectedTemplateId.value) {
          selectedTemplateId.value = templates.value[0].id
        }
      }
    } catch (error) {
      console.error('Failed to load template catalog:', error)
    } finally {
      isLoading.value = false
    }
  }

  // 强行注入单个模板/草稿数据 (专供 SCANNER 送达 STUDIO 时调用)
  const setCurrentTemplate = (templateData: any) => {
    // 检查缓存列表中是否已经有这个模板，没有的话就把它推进去
    const existingIndex = templates.value.findIndex(t => t.id === templateData.id)
    if (existingIndex > -1) {
      templates.value[existingIndex] = templateData
    } else {
      templates.value.push(templateData)
    }
    
    // 强制选中这个草稿/模板
    selectedTemplateId.value = templateData.id
  }

  // 选中的模板对象
  const currentTemplate = computed(() => {
    return templates.value.find(t => t.id === selectedTemplateId.value) || null
  })

  // 暴露出的参数列表
  const currentExposedParams = computed(() => {
    return currentTemplate.value?.exposed_params || []
  })

  return {
    // State
    templates,
    selectedTemplateId,
    isLoading,
    currentParams,
    
    // Getters
    currentTemplate,
    currentExposedParams,
    
    // Actions
    loadCatalog,
    setCurrentTemplate 
  }
})