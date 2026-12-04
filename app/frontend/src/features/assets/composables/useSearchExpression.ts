// features/assets/composables/useSearchExpression.ts
import { ref, computed } from 'vue'
import type { SearchExpression, AssetType } from '../types'

/**
 * 解析搜索表达式
 * 支持格式:
 * - type:lora
 * - size<1G
 * - size>500M
 * - tag:anime
 * - base:sdxl
 */
export function useSearchExpression() {
  const rawExpression = ref('')
  const parseError = ref<string | null>(null)

  // 解析后的表达式
  const parsedExpression = computed<SearchExpression | null>(() => {
    if (!rawExpression.value.trim()) return null

    parseError.value = null
    const result: SearchExpression = {}

    try {
      const parts = rawExpression.value.split(/\s+/)

      for (const part of parts) {
        // type:xxx
        if (part.startsWith('type:')) {
          const type = part.substring(5) as AssetType
          if (!result.type) result.type = []
          result.type.push(type)
        }
        // size<1G, size>500M, size=2G
        else if (/^size([<>=]+)(\d+(?:\.\d+)?)(B|KB|MB|GB)$/i.test(part)) {
          const match = part.match(/^size([<>=]+)(\d+(?:\.\d+)?)(B|KB|MB|GB)$/i)
          if (match) {
            result.size = {
              operator: match[1] as any,
              value: parseFloat(match[2]),
              unit: match[3].toUpperCase() as any
            }
          }
        }
        // tag:xxx
        else if (part.startsWith('tag:')) {
          const tag = part.substring(4)
          if (!result.tags) result.tags = []
          result.tags.push(tag)
        }
        // base:xxx
        else if (part.startsWith('base:')) {
          result.baseModel = part.substring(5)
        }
        // 普通文本搜索
        else {
          if (!result.text) result.text = ''
          result.text += (result.text ? ' ' : '') + part
        }
      }

      return result
    } catch (err) {
      parseError.value = err instanceof Error ? err.message : 'Invalid expression'
      return null
    }
  })

  // 转换为字节
  const convertToBytes = (value: number, unit: string): number => {
    const units: Record<string, number> = {
      B: 1,
      KB: 1024,
      MB: 1024 * 1024,
      GB: 1024 * 1024 * 1024
    }
    return value * (units[unit] || 1)
  }

  // 应用表达式到筛选条件
  const applyToFilters = () => {
    const expr = parsedExpression.value
    if (!expr) return {}

    const filters: any = {}

    if (expr.type) filters.type = expr.type
    if (expr.tags) filters.tags = expr.tags
    if (expr.baseModel) filters.baseModel = expr.baseModel
    if (expr.text) filters.search = expr.text

    if (expr.size) {
      const bytes = convertToBytes(expr.size.value, expr.size.unit)
      switch (expr.size.operator) {
        case '<':
          filters.maxSize = bytes
          break
        case '>':
          filters.minSize = bytes
          break
        case '=':
          filters.minSize = bytes * 0.9
          filters.maxSize = bytes * 1.1
          break
        case '<=':
          filters.maxSize = bytes
          break
        case '>=':
          filters.minSize = bytes
          break
      }
    }

    return filters
  }

  // 设置表达式
  const setExpression = (expr: string) => {
    rawExpression.value = expr
  }

  // 清空表达式
  const clearExpression = () => {
    rawExpression.value = ''
    parseError.value = null
  }

  return {
    rawExpression,
    parsedExpression,
    parseError,
    setExpression,
    clearExpression,
    applyToFilters
  }
}
