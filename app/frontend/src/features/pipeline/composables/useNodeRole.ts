import { computed, type Ref } from 'vue'

export type NodeRole = 'input' | 'output' | 'processor'

export const roleMeta: Record<NodeRole, { color: string; icon: string; label: string }> = {
  input:     { color: '#f59e0b', icon: 'ArrowDownToLine', label: 'INPUT' },
  output:    { color: '#22d3ee', icon: 'ArrowUpFromLine', label: 'OUTPUT' },
  processor: { color: '#a855f7', icon: 'Sparkles', label: 'NODE' },
}

export function useNodeRole(
  nodeType: Ref<string | undefined> | (() => string | undefined),
  category: Ref<string | undefined> | (() => string | undefined),
  icon: Ref<string | undefined> | (() => string | undefined),
  role?: Ref<string | undefined> | (() => string | undefined),
) {
  const resolve = <T>(v: Ref<T | undefined> | (() => T | undefined)): T | undefined =>
    typeof v === 'function' ? (v as () => T | undefined)() : (v as Ref<T | undefined>).value

  const nodeRole = computed<NodeRole>(() => {
    // 优先使用 Manifest 声明的 role
    const declaredRole = role ? resolve(role) : undefined
    if (declaredRole === 'input') return 'input'
    if (declaredRole === 'output') return 'output'

    // param_schema 节点默认视为 input
    if (resolve(category) === 'param_schema') return 'input'

    // 向后兼容：旧节点无 role 字段时，fallback 到命名约定
    const type = resolve(nodeType) || ''
    if (/(_input|input$)/i.test(type)) return 'input'
    if (/(_output|output$|save|preview)/i.test(type)) return 'output'
    return 'processor'
  })

  const defaultIcon = computed(() => {
    if (resolve(category) === 'param_schema') return resolve(icon) || 'FileText'
    return resolve(icon) || roleMeta[nodeRole.value].icon
  })

  return { nodeRole, defaultIcon }
}
