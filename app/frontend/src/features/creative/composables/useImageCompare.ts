// frontend/src/features/creative/composables/useImageCompare.ts

import { ref, computed } from 'vue'
import type { GenerationResult, ParamDiff } from '../types'

export function useImageCompare() {
    const compareMode = ref(false)
    const imageA = ref<GenerationResult | null>(null)
    const imageB = ref<GenerationResult | null>(null)
    const sliderPosition = ref(50) // 0-100

    // 开启对比模式
    function startCompare(resultA: GenerationResult, resultB: GenerationResult) {
        imageA.value = resultA
        imageB.value = resultB
        compareMode.value = true
        sliderPosition.value = 50
    }

    // 关闭对比模式
    function stopCompare() {
        compareMode.value = false
        imageA.value = null
        imageB.value = null
    }

    // 参数差异
    const paramDiff = computed<ParamDiff>(() => {
        if (!imageA.value || !imageB.value) return {}

        const diff: ParamDiff = {}
        const allKeys = new Set([
            ...Object.keys(imageA.value.params),
            ...Object.keys(imageB.value.params)
        ])

        allKeys.forEach(key => {
            const valueA = imageA.value!.params[key]
            const valueB = imageB.value!.params[key]

            if (JSON.stringify(valueA) !== JSON.stringify(valueB)) {
                diff[key] = {
                    old: valueA,
                    new: valueB
                }
            }
        })

        return diff
    })

    return {
        compareMode,
        imageA,
        imageB,
        sliderPosition,
        paramDiff,
        startCompare,
        stopCompare
    }
}
