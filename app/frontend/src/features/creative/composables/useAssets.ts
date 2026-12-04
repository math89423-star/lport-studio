// features/creative/composables/useAssets.ts
// 资产列表获取 — 从 ComfyUI 实例实时获取 checkpoint/LoRA/VAE 等可用模型
// 模块级单例：多组件共享缓存，GPU 切换自动重拉
//
// 刷新策略（覆盖下载/删除/挪动三种场景）：
//   1. 焦点刷新：getAssets 被调用时，缓存 > 30s → 后台静默重扫
//   2. 手动刷新：SelectParam 旁 ⚡按钮 → 即时全量重扫
//   3. 后台轮询：资产选择器可见时每 30s 轻量拉取
//   4. GPU 切换：立即重拉

import { ref, watch, onUnmounted } from 'vue'
import { get, post } from '@/utils/request'
import { useGpuMonitor } from './useGpuMonitor'

// ── API 响应类型 ──
interface AssetItem {
  path?: string
  name?: string
}

interface AssetModelsResponse {
  message: string
  data: Record<string, Array<string | AssetItem>>
}

// ── asset_category 扫描值 → API 响应 key 映射 ──
const CATEGORY_API_KEY: Record<string, string> = {
  checkpoint: 'checkpoints',
  lora: 'loras',
  vae: 'vaes',
  controlnet: 'controlnets',
  clip: 'clip',
  upscale_model: 'upscale_models',
}

// ── 模块级单例状态 ──
const _assetCache = ref<Record<string, string[]>>({})
const _loading = ref(false)
const _lastFetchTime = ref(0)           // 最近一次成功拉取的时间戳 (ms)
const _lastGpuId = ref(-1)             // 最近一次拉取时的 GPU ID
const _refreshing = ref(false)         // 是否正在触发后端重扫
let _pollTimer: ReturnType<typeof setInterval> | null = null
let _pollRefCount = 0                  // 引用计数：多少组件正在观察资产
let _watchInstalled = false

async function _fetchAssets(gpuId: number) {
  if (_loading.value) return
  _loading.value = true
  try {
    const query = gpuId > 0 ? `?gpu_id=${gpuId}` : ''
    const res = await get<AssetModelsResponse>(`/api/assets/models${query}`)
    const data = res.data || {}
    const cache: Record<string, string[]> = {}
    for (const [key, items] of Object.entries(data)) {
      if (Array.isArray(items)) {
        cache[key] = items.map((item) =>
          typeof item === 'string' ? item : (item.path || item.name || String(item))
        )
      }
    }
    _assetCache.value = cache
    _lastFetchTime.value = Date.now()
    _lastGpuId.value = gpuId
  } catch (err) {
    console.error('获取资产列表失败:', err)
  } finally {
    _loading.value = false
  }
}

/** 触发后端重扫 ComfyUI 实例资产，完成后重新拉取 */
async function _refreshAndFetch(gpuId: number) {
  if (_refreshing.value) return
  _refreshing.value = true
  try {
    const body: Record<string, number> = {}
    if (gpuId > 0) body.gpu_id = gpuId
    await post<any>('/api/assets/refresh', body)
    // 重扫完成后拉最新数据
    await _fetchAssets(gpuId)
  } catch (err) {
    console.error('刷新资产失败:', err)
  } finally {
    _refreshing.value = false
  }
}

export function useAssets() {
  const { selectedGpuId } = useGpuMonitor()

  // 首次挂载拉取
  _fetchAssets(selectedGpuId.value)

  // GPU 切换自动重拉（watch 只安装一次）
  if (!_watchInstalled) {
    _watchInstalled = true
    watch(selectedGpuId, (newId) => {
      _fetchAssets(newId)
    })
  }

  /** 启动后台轮询（资产选择器可见时调用） */
  function startPolling() {
    _pollRefCount++
    if (_pollTimer) return  // 已在轮询
    _pollTimer = setInterval(() => {
      if (_lastFetchTime.value > 0 && Date.now() - _lastFetchTime.value > 30_000) {
        _fetchAssets(_lastGpuId.value)
      }
    }, 30_000)
  }

  /** 停止后台轮询（资产选择器关闭时调用） */
  function stopPolling() {
    _pollRefCount = Math.max(0, _pollRefCount - 1)
    if (_pollRefCount === 0 && _pollTimer) {
      clearInterval(_pollTimer)
      _pollTimer = null
    }
  }

  /** 获取指定类别的资产列表（自动检测过期） */
  function getAssets(category?: string): string[] {
    if (!category) return []

    // 焦点刷新：缓存过期 → 后台静默重扫
    const cacheAge = Date.now() - _lastFetchTime.value
    if (_lastFetchTime.value > 0 && cacheAge > 30_000 && !_refreshing.value) {
      _refreshAndFetch(_lastGpuId.value)
    }

    const apiKey = CATEGORY_API_KEY[category]
    if (!apiKey) return []
    return _assetCache.value[apiKey] || []
  }

  /** 手动刷新：强制重扫 ComfyUI 实例（用户点 ⚡ 按钮） */
  async function refreshNow(gpuId?: number) {
    const targetId = gpuId ?? _lastGpuId.value
    await _refreshAndFetch(targetId)
  }

  return {
    assetCache: _assetCache,
    loading: _loading,
    refreshing: _refreshing,
    lastFetchTime: _lastFetchTime,
    getAssets,
    refreshNow,
    startPolling,
    stopPolling,
  }
}
