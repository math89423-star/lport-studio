// frontend/src/features/workbench/composables/useBatchGeneration.ts

import { ref } from 'vue'
import type { Task, BatchParams } from '../types'
import { post } from '../../../utils/request'

export function useBatchGeneration() {
    const generating = ref(false)
    const progress = ref(0)

    // 批量生成
    async function generateBatch(batchParams: BatchParams): Promise<Task[]> {
        generating.value = true
        progress.value = 0

        const tasks: Task[] = []

        try {
            const total = batchParams.params_list.length

            for (let i = 0; i < total; i++) {
                const params = batchParams.params_list[i]

                const data = await post<any>('/api/generate/submit', {
                    template_id: batchParams.template_id,
                    params: params,
                    gpu_id: batchParams.probe_id,
                    priority: batchParams.priority || 0
                })

                const task: Task = {
                    id: data.task_id,
                    template_id: batchParams.template_id,
                    template_name: data.template_name || 'Unknown',
                    params: params,
                    status: 'pending',
                    progress: 0,
                    probe_id: batchParams.probe_id,
                    created_at: Date.now()
                }

                tasks.push(task)

                // 更新进度
                progress.value = ((i + 1) / total) * 100
            }

            return tasks

        } catch (error) {
            console.error('Batch generation failed:', error)
            throw error

        } finally {
            generating.value = false
            progress.value = 0
        }
    }

    // 生成参数变体（用于批量生成）
    function generateParamVariants(
        baseParams: Record<string, any>,
        variantKey: string,
        variantValues: any[]
    ): Array<Record<string, any>> {
        return variantValues.map(value => ({
            ...baseParams,
            [variantKey]: value
        }))
    }

    // 生成种子序列
    function generateSeedSequence(
        baseParams: Record<string, any>,
        count: number,
        startSeed?: number
    ): Array<Record<string, any>> {
        const seed = startSeed || Math.floor(Math.random() * 2147483647)
        const variants: Array<Record<string, any>> = []

        for (let i = 0; i < count; i++) {
            variants.push({
                ...baseParams,
                seed: seed + i
            })
        }

        return variants
    }

    return {
        generating,
        progress,
        generateBatch,
        generateParamVariants,
        generateSeedSequence
    }
}
