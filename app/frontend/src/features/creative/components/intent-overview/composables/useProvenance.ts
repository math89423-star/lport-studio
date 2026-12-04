/**
 * useProvenance - 统一的 Provenance 判定逻辑
 *
 * v3.0 Pass B-1: 支持 LLM 自报的 user_stated_fields
 *
 * 优先级：
 * 1. LLM 自报（user_stated_fields 列表）
 * 2. Python 字符串匹配（provenance.xxx）
 * 3. 默认为 llm_inferred
 */

import { computed } from 'vue'
import type { StructuredIntent, DimensionField } from '@/core/api/copilot'

export function useProvenance(intent: StructuredIntent | null) {
  /**
   * 检查某个字段路径是否为用户明确指定
   *
   * @param fieldPath - 字段路径，如 "character.anchored_identity" 或 "outfit.type_cn"
   * @returns 'user_stated' | 'llm_inferred' | 'llm_default'
   */
  const getFieldProvenance = (fieldPath: string): string => {
    if (!intent) return 'llm_default'

    // 优先级 1: LLM 自报的 user_stated_fields
    if (intent.user_stated_fields && intent.user_stated_fields.includes(fieldPath)) {
      return 'user_stated'
    }

    // 优先级 2: Python 字符串匹配的 provenance
    const parts = fieldPath.split('.')
    if (parts.length >= 2) {
      const dimensionKey = parts[0]
      const fieldKey = parts.slice(1).join('.')

      const dimension = intent.dimensions?.[dimensionKey as keyof typeof intent.dimensions] as DimensionField | undefined
      if (dimension?.provenance) {
        const prov = dimension.provenance[fieldKey]
        if (prov) return prov
      }
    }

    // 默认为 llm_inferred
    return 'llm_inferred'
  }

  /**
   * 检查某个维度是否有用户明确指定的字段
   */
  const dimensionHasUserStatedFields = (dimensionKey: string): boolean => {
    if (!intent?.user_stated_fields) return false
    return intent.user_stated_fields.some(path => path.startsWith(`${dimensionKey}.`))
  }

  /**
   * 获取某个维度中所有用户明确指定的字段路径
   */
  const getUserStatedFieldsInDimension = (dimensionKey: string): string[] => {
    if (!intent?.user_stated_fields) return []
    return intent.user_stated_fields
      .filter(path => path.startsWith(`${dimensionKey}.`))
      .map(path => path.substring(dimensionKey.length + 1)) // 移除 "dimensionKey." 前缀
  }

  /**
   * 判断某个字段是否为用户锁定（user_stated）
   */
  const isUserStated = (fieldPath: string): boolean => {
    return getFieldProvenance(fieldPath) === 'user_stated'
  }

  /**
   * 判断某个字段是否为 LLM 推断
   */
  const isLLMInferred = (fieldPath: string): boolean => {
    const prov = getFieldProvenance(fieldPath)
    return prov === 'llm_inferred' || prov === 'llm_default'
  }

  return {
    getFieldProvenance,
    dimensionHasUserStatedFields,
    getUserStatedFieldsInDimension,
    isUserStated,
    isLLMInferred
  }
}
