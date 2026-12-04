// frontend/src/stores/appStore.ts
import { defineStore, storeToRefs } from 'pinia'
import { ref, computed } from 'vue'
import { useStorage } from '@vueuse/core'

import { useComputeStore } from './computeStore'
import { useWorkflowStore } from './workflowStore'
import { useGalleryStore } from './galleryStore'

import { get, post } from '../utils/request'
import { useThemeStore } from './themeStore'

export const useAppStore = defineStore('app', () => {
  const computeStore = useComputeStore()
  const workflowStore = useWorkflowStore()
  const galleryStore = useGalleryStore()

  const {
    gpuConfigs, activeGpuId, availableCheckpoints, availableLoras,
    availableControlNets, availableUpscaleModels, isRefreshingModels,
    activeGpuConfig, totalVram
  } = storeToRefs(computeStore)

  const {
    activeWorkflowName, workflowNodes, workflowEdges, rawComfyJSON,
    selectedNodeId, customWorkflow, activeNodes, vramEstimate
  } = storeToRefs(workflowStore)
  
  const viewMode = useStorage<'creative' | 'workflow' | 'config' | 'assets' | 'library'>('app_view_mode', 'creative')
  const prompt = useStorage<string>('app_prompt', '')
  const negativePrompt = useStorage<string>('app_neg_prompt', 'blurry, lowres, bad anatomy, bad hands, jpeg artifacts')
  const steps = useStorage<number>('app_steps', 30)
  const cfg = useStorage<number>('app_cfg', 7.0)
  const denoise = useStorage<number>('app_denoise', 1.0)
  const seed = useStorage<number>('app_seed', -1)
  const taskType = useStorage<string>('app_task_type', 'txt2img')

  // 单机模式：模式恒为 server（MySQL+本机执行）。
  // 导出名保留（isDesktop 恒 false，兼容残留引用）。
  const appMode = ref<'desktop' | 'server'>('server')
  const isModeLoaded = ref(false)

  const initSystemMode = async () => {
    if (isModeLoaded.value) return appMode.value;

    try {
      // 单次确认 — 后端恒返 server；失败也不改值（默认即 server）
      await get<{app_mode: string}>('/api/system/mode')
      appMode.value = 'server'
      localStorage.setItem('app_mode_cache', 'server')
      computeStore.fetchGpuConfigs()
      setTimeout(() => computeStore.fetchGlobalAssets(true), 1000)
    } catch (e) {
      console.error("🌐 [SYSTEM CORE] 模式确认失败，保持单机 server:", e)
    } finally {
      isModeLoaded.value = true
    }
    return appMode.value
  }

  const isDesktop = computed(() => appMode.value === 'desktop')
  const isServer = computed(() => appMode.value === 'server')

  const upscaleFactor = ref(2.0)
  const selectedUpscaleModel = ref<string>('')
  const selectedPreprocessors = ref<string[]>(['Canny'])
  const upscaleMethod = ref('nearest-exact')
  const upscaleDenoise = ref(0.35)
  const enableLatentUpscale = ref(false)
  const img2imgUpscaleFactor = ref(1.5)
  const latentUpscaleMethod = ref('bicubic')
  const prepParams = ref({
    Canny: { low_threshold: 100, high_threshold: 200, resolution: 512 },
    Depth: { bg_threshold: 0.1, resolution: 512 },
    Lineart: { resolution: 512 },
    OpenPose: { detect_hand: 'disable', detect_face: 'enable', detect_body: 'enable', resolution: 512 }
  })

  const isGenerating = ref<boolean>(false)
  const currentTaskId = ref<string | null>(null)
  const baseImageFile = ref<File | null>(null)
  const activeEventSource = ref<EventSource | null>(null)

  const llmConfigs = ref<any[]>([])
  const activeLlmId = ref<number | null>(null)

  const actualTaskType = computed(() => {
    if (['upscale', 'preprocess'].includes(taskType.value)) return taskType.value
    return (rawComfyJSON.value && Object.keys(rawComfyJSON.value).length > 0) ? 'custom_workflow' : taskType.value
  })

  const needsPrompt = computed(() => ['txt2img', 'img2img', 'custom_workflow'].includes(actualTaskType.value))

  const stopGeneration = async () => {
    if (!currentTaskId.value) return
    if (activeEventSource.value) {
      activeEventSource.value.close()
      activeEventSource.value = null
    }
    try {
      try {
        await post(`/api/generate/stop/${currentTaskId.value}`)
      } catch { console.warn("⚠️ 中断请求未被后端受理") }
    } catch(e) { console.error("停止任务时发生网络错误", e) }
    finally {
      isGenerating.value = false
      currentTaskId.value = null
    }
  }

  const clearAllMemory = () => {
    galleryStore.clearGallery()
    customWorkflow.value = null
  }

  // 主题管理 — 委托给 useThemeStore (唯一信源)
  // theme / setTheme 已移至 @/stores/themeStore.ts
  // 此处保留 theme ref 用于向后兼容 (其他文件可能 import { useAppStore } 后读 .theme)
  const theme = useStorage<string>('app_theme', 'dark')

  function setTheme(newTheme: 'dark' | 'light') {
    const themeStore = useThemeStore()
    themeStore.setTheme(newTheme)
    theme.value = newTheme // 同步本地 ref 保持兼容
  }

  // Copilot 状态
  const isCopilotOpen = ref(false)
  const toggleCopilot = () => {
    isCopilotOpen.value = !isCopilotOpen.value
  }

  return {
    appMode, isModeLoaded, isDesktop, isServer, initSystemMode, // 🚨 暴露新状态
    theme, setTheme, isCopilotOpen, toggleCopilot, // 主题和 Copilot
    viewMode, prompt, negativePrompt, steps, cfg, denoise, seed, taskType,
    upscaleFactor, selectedUpscaleModel, selectedPreprocessors, upscaleMethod,
    upscaleDenoise, enableLatentUpscale, img2imgUpscaleFactor, latentUpscaleMethod, prepParams,
    isGenerating, currentTaskId, baseImageFile, actualTaskType, needsPrompt, stopGeneration,
    clearAllMemory,
    llmConfigs, activeLlmId,
    gpuConfigs, activeGpuId, availableCheckpoints, availableLoras,
    availableControlNets, availableUpscaleModels, isRefreshingModels,
    activeGpuConfig, totalVram,
    refreshHostModels: computeStore.refreshHostModels,
    restartGpu: computeStore.restartGpu,
    activeWorkflowName, workflowNodes, workflowEdges, rawComfyJSON,
    selectedNodeId, customWorkflow, activeNodes, vramEstimate,
    loadTemplate: workflowStore.loadTemplate,
    addLoraNode: workflowStore.addLoraNode,
    addControlNetNode: workflowStore.addControlNetNode,
    removeLoraNode: workflowStore.removeLoraNode,
    removeControlNetNode: workflowStore.removeControlNetNode,
    applyMutations: workflowStore.applyMutations,
    galleryHistory: storeToRefs(galleryStore).galleryHistory,
    currentImageUrl: storeToRefs(galleryStore).currentImageUrl,
    removeFromHistory: galleryStore.removeFromHistory,
    activeEventSource
  }
})
