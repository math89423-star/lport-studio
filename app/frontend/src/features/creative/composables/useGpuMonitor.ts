// frontend/src/features/creative/composables/useGpuMonitor.ts
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { get, post } from '../../../utils/request'

export interface GpuInfo {
  id: number
  instance_name: string
  hardware_name: string
  url: string
  is_active: boolean
  total_vram: number
  used_vram: number
  free_vram: number
  utilization: number
  temperature: number
  power_usage: number
  queue_length: number
  status: 'healthy' | 'warning' | 'critical'
  comfyui_status: string
}

export interface ClusterStats {
  total_gpus: number
  total_vram: number
  avg_utilization: number
}

// ── Module-level singleton state ──
// All callers share the same GPU list, selection, and polling lifecycle.
const _gpus = ref<GpuInfo[]>([])
const _clusterStats = ref<ClusterStats>({
  total_gpus: 0,
  total_vram: 0,
  avg_utilization: 0
})
const _loading = ref(false)
const _error = ref<string | null>(null)
const _selectedGpuId = ref<number>(-1) // -1 = AUTO
let _pollingInterval: number | null = null
let _refCount = 0

// 当前选择的 GPU
const _selectedGpu = computed(() => {
  if (_selectedGpuId.value === -1) return null
  return _gpus.value.find(gpu => gpu.id === _selectedGpuId.value) || null
})

// 获取 GPU 状态 — 从 probes API 获取实例名+硬件信息
async function _fetchGpuStatus() {
  try {
    _loading.value = true
    _error.value = null

    const data = await get<any>('/api/probes/')
    const probes = data.probes || []

    _gpus.value = probes.map((p: any) => {
      // 在线状态：comfyui_status === 'online' 且 is_active 为真
      const isOnline = p.comfyui_status === 'online' || p.gpu_status === 'online'
      return {
        id: Number(p.id),
        instance_name: p.name || '未命名实例',
        hardware_name: p.gpu_info?.name || 'Unknown',
        url: p.url || '',
        is_active: isOnline,
        total_vram: p.gpu_info?.vram_total || 0,
        used_vram: p.gpu_info?.vram_used || 0,
        free_vram: (p.gpu_info?.vram_total || 0) - (p.gpu_info?.vram_used || 0),
        utilization: p.gpu_info?.utilization || 0,
        temperature: p.gpu_info?.temperature || 0,
        power_usage: p.gpu_info?.power_usage || 0,
        queue_length: p.queue_depth || 0,
        status: isOnline ? 'healthy' : (p.gpu_status === 'warning' ? 'warning' : 'critical'),
        comfyui_status: p.comfyui_status || 'offline'
      }
    })

    _clusterStats.value = {
      total_gpus: _gpus.value.length,
      total_vram: _gpus.value.reduce((sum, g) => sum + g.total_vram, 0),
      avg_utilization: 0
    }
  } catch (err) {
    _error.value = err instanceof Error ? err.message : 'Unknown error'
    console.error('Failed to fetch probes:', err)
  } finally {
    _loading.value = false
  }
}

function _startPolling(interval: number = 3000) {
  _fetchGpuStatus()
  _pollingInterval = window.setInterval(() => {
    _fetchGpuStatus()
  }, interval)
}

function _stopPolling() {
  if (_pollingInterval !== null) {
    clearInterval(_pollingInterval)
    _pollingInterval = null
  }
}

export function useGpuMonitor() {
  // 组件挂载时引用计数+1，首次启动轮询
  onMounted(() => {
    _refCount++
    if (_refCount === 1) {
      _startPolling()
    }
  })

  // 组件卸载时引用计数-1，归零时停止轮询
  onUnmounted(() => {
    _refCount = Math.max(0, _refCount - 1)
    if (_refCount === 0) {
      _stopPolling()
    }
  })

  // 选择 GPU
  const selectGpu = (gpuId: number) => {
    _selectedGpuId.value = gpuId
  }

  // 推荐 GPU
  const recommendGpu = async (requiredVram: number): Promise<number> => {
    try {
      const data = await post<any>('/api/system/gpus/recommend', { required_vram: requiredVram })
      return data.recommended_gpu
    } catch (err) {
      console.error('Failed to recommend GPU:', err)
      return -1
    }
  }

  // 获取显存使用率百分比
  const getVramPercent = (gpu: GpuInfo): number => {
    if (gpu.total_vram === 0) return 0
    return Math.round((gpu.used_vram / gpu.total_vram) * 100)
  }

  // 获取显存状态颜色
  const getVramColor = (percent: number): string => {
    if (percent >= 95) return '#ff3333'
    if (percent >= 80) return '#ff9900'
    if (percent >= 60) return '#ffcc00'
    return '#00ff88'
  }

  // 获取温度状态颜色
  const getTempColor = (temperature: number): string => {
    if (temperature >= 85) return '#ff3333'
    if (temperature >= 75) return '#ff9900'
    if (temperature >= 60) return '#ffcc00'
    return '#00ccff'
  }

  // 格式化显存大小
  const formatVram = (vramMB: number): string => {
    if (vramMB >= 1024) {
      return `${(vramMB / 1024).toFixed(1)} GB`
    }
    return `${vramMB} MB`
  }

  return {
    gpus: _gpus,
    clusterStats: _clusterStats,
    loading: _loading,
    error: _error,
    selectedGpuId: _selectedGpuId,
    selectedGpu: _selectedGpu,
    fetchGpuStatus: _fetchGpuStatus,
    startPolling: _startPolling,
    stopPolling: _stopPolling,
    selectGpu,
    recommendGpu,
    getVramPercent,
    getVramColor,
    getTempColor,
    formatVram
  }
}
