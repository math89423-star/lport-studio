// features/library/composables/useCompare.ts
import { ref, computed } from 'vue'
import type { CompareItem, ParamDiff, HistoryItem } from '../types'

export function useCompare(items: () => HistoryItem[]) {
  const compareItems = ref<CompareItem[]>([])
  const isCompareMode = ref(false)

  // 添加对比项
  const addCompareItem = (item: CompareItem) => {
    if (compareItems.value.length >= 4) {
      // 最多对比 4 个
      return false
    }

    if (!compareItems.value.find(i => i.id === item.id)) {
      compareItems.value.push(item)
    }

    return true
  }

  // 移除对比项
  const removeCompareItem = (itemId: string) => {
    compareItems.value = compareItems.value.filter(i => i.id !== itemId)
  }

  // 清空对比
  const clearCompare = () => {
    compareItems.value = []
    isCompareMode.value = false
  }

  // 开始对比
  const startCompare = () => {
    if (compareItems.value.length < 2) {
      return false
    }
    isCompareMode.value = true
    return true
  }

  // 打开对比（根据 ID 列表）
  const openCompare = (itemIds: string[] | Set<string>) => {
    const ids = Array.isArray(itemIds) ? itemIds : Array.from(itemIds)

    if (ids.length < 2) {
      alert('请至少选择 2 个项目进行对比')
      return false
    }

    if (ids.length > 4) {
      alert('最多只能对比 4 个项目')
      return false
    }

    // 清空现有对比项
    compareItems.value = []

    // 从 items 中查找并添加
    const allItems = items()
    ids.forEach(id => {
      const item = allItems.find(i => i.id === id)
      if (item) {
        compareItems.value.push({
          id: item.id,
          image_url: item.image_url,
          params: item.params
        })
      }
    })

    if (compareItems.value.length >= 2) {
      isCompareMode.value = true
      return true
    }

    return false
  }

  // 计算参数差异
  const paramDiffs = computed<ParamDiff[]>(() => {
    if (compareItems.value.length < 2) return []

    const allKeys = new Set<string>()
    compareItems.value.forEach(item => {
      Object.keys(item.params).forEach(key => allKeys.add(key))
    })

    const diffs: ParamDiff[] = []

    allKeys.forEach(key => {
      const values = compareItems.value.map(item => ({
        itemId: item.id,
        value: item.params[key],
        changed: false
      }))

      // 检查是否有差异
      const firstValue = values[0].value
      const hasChange = values.some(v =>
        JSON.stringify(v.value) !== JSON.stringify(firstValue)
      )

      if (hasChange) {
        values.forEach(v => {
          v.changed = JSON.stringify(v.value) !== JSON.stringify(firstValue)
        })
      }

      diffs.push({
        key,
        label: _formatParamLabel(key),
        values
      })
    })

    // 将有差异的参数排在前面
    return diffs.sort((a, b) => {
      const aHasChange = a.values.some(v => v.changed)
      const bHasChange = b.values.some(v => v.changed)
      if (aHasChange && !bHasChange) return -1
      if (!aHasChange && bHasChange) return 1
      return 0
    })
  })

  // 格式化参数标签
  const _formatParamLabel = (key: string): string => {
    const labels: Record<string, string> = {
      prompt: '提示词',
      negative_prompt: '负面提示词',
      width: '宽度',
      height: '高度',
      steps: '采样步数',
      cfg_scale: 'CFG Scale',
      sampler: '采样器',
      seed: '种子',
      denoising_strength: '重绘强度'
    }
    return labels[key] || key
  }

  return {
    compareItems,
    isCompareMode,
    paramDiffs,
    addCompareItem,
    removeCompareItem,
    clearCompare,
    startCompare,
    openCompare,
    compareModalOpen: isCompareMode
  }
}
