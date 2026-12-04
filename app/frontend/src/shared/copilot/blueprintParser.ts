// shared/copilot/blueprintParser.ts — ::blueprint 块解析

import type { BlueprintBlock, BlueprintMutations } from './types'

export interface ParsedBlueprint {
  cleanContent: string
  blueprint: BlueprintBlock | null
}

/**
 * 解析 LLM 回复中的 ::blueprint ... ::end 块。
 *
 * 成功 → 返回剥离 blueprint 后的 cleanContent + 结构化 BlueprintBlock。
 * 失败 → 降级返回 cleanContent = 原始 content, blueprint = null。
 */
export function parseBlueprintBlock(content: string): ParsedBlueprint {
  const regex = /::blueprint\s*\n([\s\S]*?)\n?::end/
  const match = content.match(regex)
  if (!match) return { cleanContent: content, blueprint: null }

  try {
    const raw = match[1].trim()
    const parsed = JSON.parse(raw)

    // 基本结构校验
    if (!parsed.mutations || typeof parsed.mutations !== 'object') {
      return { cleanContent: content, blueprint: null }
    }

    const mutations: BlueprintMutations = {
      add_nodes: Array.isArray(parsed.mutations.add_nodes)
        ? parsed.mutations.add_nodes
        : [],
      remove_nodes: Array.isArray(parsed.mutations.remove_nodes)
        ? parsed.mutations.remove_nodes
        : [],
      modify_inputs: parsed.mutations.modify_inputs || {},
      add_edges: Array.isArray(parsed.mutations.add_edges)
        ? parsed.mutations.add_edges
        : [],
      remove_edges: Array.isArray(parsed.mutations.remove_edges)
        ? parsed.mutations.remove_edges
        : [],
      set_breakpoints: Array.isArray(parsed.mutations.set_breakpoints)
        ? parsed.mutations.set_breakpoints
        : [],
      clear_breakpoints: Array.isArray(parsed.mutations.clear_breakpoints)
        ? parsed.mutations.clear_breakpoints
        : [],
      set_gpu: parsed.mutations.set_gpu ?? null,
    }

    const blueprint: BlueprintBlock = {
      summary: String(parsed.summary || '拓扑变更'),
      mutations,
      status: 'pending',
      autoExecute: parsed.auto_execute === true,
      confidence: parsed.confidence ?? 0.0,
    }

    const cleanContent = content.replace(regex, '').trim()
    return { cleanContent, blueprint }
  } catch {
    return { cleanContent: content, blueprint: null }
  }
}
