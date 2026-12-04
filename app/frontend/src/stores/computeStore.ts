// frontend/src/stores/computeStore.ts
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { useStorage } from '@vueuse/core'
import { useWorkflowStore } from './workflowStore'
import { useAppStore } from './appStore'
import { get, post } from '../utils/request'

export const useComputeStore = defineStore('compute', () => {
  // --- 算力节点配置 ---
  const gpuConfigs = ref<any[]>([])
  const activeGpuId = useStorage<number | string | null>('app_active_gpu_id', 'auto')

  // --- 模型资产状态 ---
  const availableCheckpoints = ref<string[]>([])
  const availableLoras = ref<string[]>([])
  const availableControlNets = ref<string[]>([])
  const availableUpscaleModels = ref<string[]>([])
  const isRefreshingModels = ref(false)

  // --- 资产大盘数据 ---
  const globalAssets = ref<Record<string, Record<string, string[]>>>({
    checkpoints: {}, loras: {}, controlnets: {}, upscale_models: {}, custom_nodes: {}
  })
  const objectInfo = ref<Record<string, any>>({}) 
  const nodesInfo = ref<any[]>([])
  const isFetchingAssets = ref(false)

  // 🌟 核心改动：持久化最后请求时间，防止刷新网页重复请求
  const lastFetchTime = useStorage<number>('app_last_asset_fetch', 0)
  const COOLDOWN_MS = 10000 // 设定 10 秒冷却

  const activeGpuConfig = computed(() => {
    if (activeGpuId.value === 'auto') {
        return { name: 'Auto Load Balancer', url: 'virtual_cluster' }
    }
    return gpuConfigs.value.find(g => String(g.id) === String(activeGpuId.value))
  })

  // 动态分析当前 GPU 显存总量 (UI 展示用)
  const totalVram = computed(() => {
    if (activeGpuId.value === 'auto') return 12.0
    if (!activeGpuConfig.value) return 12.0
    const name = activeGpuConfig.value.name.toLowerCase()
    if (name.includes('4060')) return 8.0
    if (name.includes('3090') || name.includes('4090')) return 24.0
    if (name.includes('4080')) return 16.0
    return 12.0 
  })

  /**
   * @param force 是否强制绕过冷却时间（用于按钮手动点击）
   */
  const fetchGlobalAssets = async (force = false) => {
    const now = Date.now()
    
    // 逻辑判定：非强制模式下，如果在冷却期内，直接拦截
    if (!force && (now - lastFetchTime.value < COOLDOWN_MS)) {
      console.log(`🧊 [AssetRadar] 冷却中，剩余 ${Math.ceil((COOLDOWN_MS - (now - lastFetchTime.value)) / 1000)}s`);
      return
    }

    if (isFetchingAssets.value) return
    
    isFetchingAssets.value = true
    try {
      const json = await get<any>('/api/assets/')
      globalAssets.value = json.data.assets
      nodesInfo.value = json.data.nodes
      objectInfo.value = json.data.object_info || {}
      // 🌟 成功后更新时间戳（同步到 localStorage）
      lastFetchTime.value = Date.now()
    } catch (e) {
      console.error("无法加载全局资产大盘", e)
    } finally {
      isFetchingAssets.value = false
    }
  }

  const fetchGpuConfigs = async () => {
    try {
      const [gpuData, statusData] = await Promise.all([
        get<any>('/api/settings/gpu'),
        get<any>('/api/system/gpu_status')
      ])
      const snapshots = statusData.data || {}
      gpuConfigs.value = gpuData.data.map((gpu: any) => ({
        ...gpu,
        status: snapshots[gpu.id]?.status || 'offline'
      }))
    } catch (e) {
      console.error("加载 GPU 列表失败", e)
    }
  } 
  /**
   * 动态拉取模型列表并尝试自动修复工作流节点参数
   */
  const refreshHostModels = async (gpuId: number | string | null) => {
    const fetchId = (gpuId === 'auto' || !gpuId) ? 'auto' : gpuId
    isRefreshingModels.value = true
    try {
      const d = await get<any>(`/api/assets/models?gpu_id=${fetchId}`)
      availableCheckpoints.value = d.data.checkpoints || []
      availableLoras.value = d.data.loras || []
      availableControlNets.value = d.data.controlnets || []
      availableUpscaleModels.value = d.data.upscale_models || []
        
        const appStore = useAppStore()
        if (availableUpscaleModels.value.length > 0 && (!appStore.selectedUpscaleModel || !availableUpscaleModels.value.includes(appStore.selectedUpscaleModel))) {
           appStore.selectedUpscaleModel = availableUpscaleModels.value[0]
        }
        
        const workflowStore = useWorkflowStore()
        if (workflowStore.rawComfyJSON) {
          for (const key in workflowStore.rawComfyJSON) {
            const node = workflowStore.rawComfyJSON[key]
            if (!node || !node.class_type || !node.inputs) continue
            // 自动补齐逻辑...
            if (node.class_type.includes('CheckpointLoader') && node.inputs.ckpt_name) {
               if (availableCheckpoints.value.length > 0 && !availableCheckpoints.value.includes(node.inputs.ckpt_name)) node.inputs.ckpt_name = availableCheckpoints.value[0]
            }
            if (node.class_type.includes('LoraLoader') && node.inputs.lora_name) {
               if (availableLoras.value.length > 0 && !availableLoras.value.includes(node.inputs.lora_name)) node.inputs.lora_name = availableLoras.value[0]
            }
            if (node.class_type.includes('ControlNetLoader') && node.inputs.control_net_name) {
               if (availableControlNets.value.length > 0 && !availableControlNets.value.includes(node.inputs.control_net_name)) node.inputs.control_net_name = availableControlNets.value[0]
            }
            if (node.class_type.includes('UpscaleModelLoader') && node.inputs.model_name) {
               if (availableUpscaleModels.value.length > 0 && !availableUpscaleModels.value.includes(node.inputs.model_name)) node.inputs.model_name = availableUpscaleModels.value[0]
            }
          }
        }
    } catch (e) {
      console.error("动态拉取模型列表失败", e)
    } finally {
      setTimeout(() => { isRefreshingModels.value = false }, 500)
    }
  }

  /**
   * 重启指定 GPU 的 ComfyUI 实例
   */
  const restartGpu = async (gpuId: number | null) => {
    if (!gpuId) return alert("⚠️ 请先在顶部下拉框中选择要重启的 GPU！")
    if (!confirm("⚠️ 危险操作：确定要硬重启该 GPU 上的 ComfyUI 服务吗？\n这将立刻中断所有该机器上正在执行和排队的任务，并且需要数十秒才能恢复联机！")) return
    try {
      const data = await post<{message: string, data: any, error?: string}>('/api/system/restart_gpu', { gpu_id: gpuId })
      if (data.message === 'success') {
        alert(`✅ 重启指令已发送！\n${data.data}`)
        isRefreshingModels.value = true
        setTimeout(() => { refreshHostModels(gpuId) }, 15000)
      } else alert(`❌ 重启失败: ${data.error}`)
    } catch(e) { alert(`❌ 重启请求发送失败: ${e}`) }
  }

  return {
    gpuConfigs, activeGpuId, availableCheckpoints, availableLoras, availableControlNets, availableUpscaleModels,
    isRefreshingModels, activeGpuConfig, totalVram, refreshHostModels, restartGpu,
    globalAssets, nodesInfo, isFetchingAssets, fetchGlobalAssets, objectInfo, lastFetchTime, 
    fetchGpuConfigs
  }
})