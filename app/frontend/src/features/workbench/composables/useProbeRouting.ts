// frontend/src/features/workbench/composables/useProbeRouting.ts

import { ref, computed } from 'vue'
import type { Probe } from '../types'
import { get } from '../../../utils/request'

export function useProbeRouting() {
    const probes = ref<Probe[]>([])
    const selectedProbeId = ref<string>('auto')
    const loading = ref(false)

    // 加载探针列表
    async function loadProbes() {
        loading.value = true
        try {
            const data = await get<any>('/api/probes/')

            // 转换为 Probe 格式
            probes.value = (data.probes || []).map((probe: any) => ({
                id: probe.id.toString(),
                name: probe.name || `GPU ${probe.id}`,
                status: probe.status || 'offline',
                vram_total: probe.gpu_info?.vram_total || 0,
                vram_used: probe.gpu_info?.vram_used || 0,
                vram_free: (probe.gpu_info?.vram_total || 0) - (probe.gpu_info?.vram_used || 0),
                gpu_name: probe.gpu_info?.name || 'Unknown',
                current_tasks: probe.queue_depth || 0,
                max_concurrent: 1
            }))
        } catch (error) {
            console.error('Failed to load probes:', error)
            probes.value = []
        } finally {
            loading.value = false
        }
    }

    // 在线探针列表
    const onlineProbes = computed(() => {
        return probes.value.filter(p => p.status === 'online')
    })

    // 可用探针列表（在线且未满载）
    const availableProbes = computed(() => {
        return onlineProbes.value.filter(p =>
            p.current_tasks < p.max_concurrent
        )
    })

    // 选择探针
    function selectProbe(probeId: string) {
        selectedProbeId.value = probeId
    }

    // 智能路由：选择最佳探针
    function getOptimalProbe(): Probe | null {
        if (availableProbes.value.length === 0) {
            return null
        }

        // 按照以下优先级选择：
        // 1. 空闲探针（无任务）
        // 2. 显存最多的探针
        // 3. 任务最少的探针

        const idleProbes = availableProbes.value.filter(p => p.current_tasks === 0)
        if (idleProbes.length > 0) {
            return idleProbes.reduce((best, current) =>
                current.vram_free > best.vram_free ? current : best
            )
        }

        return availableProbes.value.reduce((best, current) => {
            if (current.current_tasks < best.current_tasks) {
                return current
            }
            if (current.current_tasks === best.current_tasks &&
                current.vram_free > best.vram_free) {
                return current
            }
            return best
        })
    }

    // 获取探针信息
    function getProbe(probeId: string): Probe | undefined {
        return probes.value.find(p => p.id === probeId)
    }

    // 计算 VRAM 使用率
    function getVramUsagePercent(probe: Probe): number {
        if (!probe.vram_total || probe.vram_total === 0) return 0
        return Math.min(100, Math.max(0, (probe.vram_used / probe.vram_total) * 100))
    }

    return {
        probes,
        selectedProbeId,
        loading,
        onlineProbes,
        availableProbes,
        loadProbes,
        selectProbe,
        getOptimalProbe,
        getProbe,
        getVramUsagePercent
    }
}
