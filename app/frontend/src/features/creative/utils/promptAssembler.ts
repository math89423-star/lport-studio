// frontend/src/features/creative/utils/promptAssembler.ts
/**
 * 前端版 prompt 拼装规则
 * 与后端 prompt_assembler.py 同一规则，用于本地即时预览
 */

import type { SegmentedTags } from '@/core/api/plan'

export function assemblePrompt(segmented: SegmentedTags): { positive: string; negative: string } {
  const { dimension_order, dimensions, break_points, negative } = segmented

  const parts: string[] = []
  for (const dimKey of dimension_order) {
    const dim = dimensions[dimKey]
    if (!dim?.tags?.length) continue
    parts.push(dim.tags.join(', '))
    if (break_points.includes(dimKey)) {
      parts.push('BREAK')
    }
  }

  const hasBreak = parts.some(p => p === 'BREAK')
  let positive: string
  if (hasBreak) {
    const segments: string[] = []
    let current: string[] = []
    for (const part of parts) {
      if (part === 'BREAK') {
        if (current.length) segments.push(current.join(', '))
        current = []
      } else {
        current.push(part)
      }
    }
    if (current.length) segments.push(current.join(', '))
    positive = segments.join(' BREAK ')
  } else {
    positive = parts.join(', ')
  }

  const negParts = [
    ...(negative.base_line || []),
    ...(negative.anatomy_baseline || []),
    ...(negative.custom_tags || []),
  ]

  return { positive, negative: negParts.join(', ') }
}
