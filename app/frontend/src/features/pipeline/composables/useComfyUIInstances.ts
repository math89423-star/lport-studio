/**
 * ComfyUI 实例管理
 * 负责：加载实例列表、状态轮询
 */

import { ref, onMounted } from 'vue'
import { get } from '@/utils/request'

export function useComfyUIInstances() {
  const comfyuiInstances = ref<any[]>([])

  // 加载 ComfyUI 实例列表
  async function loadComfyUIInstances() {
    try {
      const data = await get<any>('/api/settings/gpu')
      comfyuiInstances.value = (data.data || []).filter((inst: any) =>
        inst.engine_type === 'comfyui' || inst.engine_type === 'local'
      )
    } catch (e) {
      console.error('加载 ComfyUI 实例失败:', e)
    }
  }

  // 自动加载并定时刷新
  onMounted(() => {
    loadComfyUIInstances()
    // 每 30 秒刷新一次实例状态
    setInterval(loadComfyUIInstances, 30000)
  })

  return {
    comfyuiInstances,
    loadComfyUIInstances
  }
}
