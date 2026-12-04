// useNodePalette.ts - Node palette grouping and filtering logic
import { computed, ref, watch } from 'vue'
import type { Ref } from 'vue'
import type { NodeDefinition } from '../types'
import { PLUGIN_DOMAIN_GROUPS, CLOUD_PROVIDER_META } from '../constants/paletteTaxonomy'
import type { DomainGroup } from '../constants/paletteTaxonomy'
import { useCustomPalette } from './useCustomPalette'
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'

export interface PaletteNode {
  definition: NodeDefinition
  displayName: string
  description: string
  icon: string
  provider?: string
  engineType?: string
}

export interface PaletteSubSection {
  key: string
  name: string
  icon: string
  order: number
  nodes: PaletteNode[]
  subSections: PaletteSubSection[]
  collapsed: boolean
  count: number
  isCustom?: boolean   // 用户自定义子分组（支持右键菜单）
}

export interface PaletteSection {
  key: string
  name: string
  icon: string
  color: string
  order: number
  nodes: PaletteNode[]
  subSections: PaletteSubSection[]
  collapsed: boolean
  count: number
  isCustom?: boolean   // 用户自建分组（支持重命名/删除）
  isSystem?: boolean   // 系统内置分组（支持重命名但不能删）
}

const STORAGE_KEY_PREFIX = 'palette.'

export function useNodePalette(availableNodes: Ref<NodeDefinition[]>) {
  const searchQuery = ref('')
  const selectedDataTypes = ref<string[]>([])
  const selectedSource = ref<'all' | 'local' | 'cloud'>('all')
  const selectedProvider = ref<string | null>(null)
  const recentNodeTypes = ref<string[]>([])
  const collapsedSections = ref<Record<string, boolean>>({})

  const customPalette = useCustomPalette()

  // 从 localStorage 恢复状态
  const loadFromStorage = () => {
    try {
      const collapsed = safeLocalStorage.getItem(STORAGE_KEY_PREFIX + 'collapsed')
      if (collapsed) collapsedSections.value = JSON.parse(collapsed)

      const recent = safeLocalStorage.getItem(STORAGE_KEY_PREFIX + 'recent')
      if (recent) recentNodeTypes.value = JSON.parse(recent)

      const filters = safeLocalStorage.getItem(STORAGE_KEY_PREFIX + 'filters')
      if (filters) {
        const parsed = JSON.parse(filters)
        selectedDataTypes.value = parsed.dataTypes || []
        selectedSource.value = parsed.source || 'all'
        selectedProvider.value = parsed.provider || null
      }
    } catch (e) {
      console.warn('Failed to load palette state from localStorage:', e)
    }
  }

  // 持久化到 localStorage（使用防抖避免频繁写入）
  let saveTimer: number | null = null
  const debouncedSave = (key: string, value: any) => {
    if (saveTimer) clearTimeout(saveTimer)
    saveTimer = window.setTimeout(() => {
      try {
        safeLocalStorage.setItem(key, JSON.stringify(value))
      } catch (e) {
        console.warn('Failed to save to localStorage:', e)
      }
      saveTimer = null
    }, 300)
  }

  watch(collapsedSections, (val) => {
    debouncedSave(STORAGE_KEY_PREFIX + 'collapsed', val)
  }, { deep: true })

  watch(recentNodeTypes, (val) => {
    debouncedSave(STORAGE_KEY_PREFIX + 'recent', val)
  }, { deep: true })

  watch([selectedDataTypes, selectedSource, selectedProvider], () => {
    debouncedSave(STORAGE_KEY_PREFIX + 'filters', {
      dataTypes: selectedDataTypes.value,
      source: selectedSource.value,
      provider: selectedProvider.value,
    })
  }, { deep: true })

  // 提取 provider（P1 阶段兼容 tags hack）
  const extractProvider = (node: NodeDefinition): string | null => {
    // P2 后优先读 metadata.provider
    if (node.metadata.provider) return node.metadata.provider

    // P1 兼容：从 tags 中提取 provider:xxx
    try {
      const providerTag = node.metadata.tags?.find(t => t.startsWith('provider:'))
      if (providerTag) return providerTag.replace('provider:', '')
    } catch (e) {
      console.warn('Failed to extract provider from tags:', e)
    }

    return null
  }

  // 提取 engineType（P1 阶段兼容 tags hack）
  const extractEngineType = (node: NodeDefinition): string | null => {
    if (node.metadata.engineType) return node.metadata.engineType

    // 从 tags 中提取 engine:xxx
    try {
      const engineTag = node.metadata.tags?.find(t => t.startsWith('engine:'))
      if (engineTag) return engineTag.replace('engine:', '')
    } catch (e) {
      console.warn('Failed to extract engineType from tags:', e)
    }

    return null
  }

  // 搜索匹配
  const matchesQuery = (node: NodeDefinition, query: string): boolean => {
    if (!query) return true
    const q = query.toLowerCase()
    const provider = extractProvider(node)
    const engineType = extractEngineType(node)
    return (
      node.metadata.displayName.toLowerCase().includes(q) ||
      node.metadata.name.toLowerCase().includes(q) ||
      node.metadata.description.toLowerCase().includes(q) ||
      node.metadata.tags.some(t => t.toLowerCase().includes(q)) ||
      !!(provider && provider.toLowerCase().includes(q)) ||
      !!(engineType && engineType.toLowerCase().includes(q))
    )
  }

  // 数据类型筛选
  const matchesDataTypes = (node: NodeDefinition, types: string[]): boolean => {
    if (types.length === 0) return true

    const allPorts = [
      ...(node.manifest?.inputs || []),
      ...(node.manifest?.outputs || []),
    ]

    if (allPorts.length > 0) {
      return allPorts.some(port => types.includes(port.dataType))
    }

    // fallback 到 schema
    const schemaProps = [
      ...Object.values(node.inputSchema?.properties ?? {}),
      ...Object.values(node.outputSchema?.properties ?? {}),
    ]
    return schemaProps.some((prop: any) => {
      const portType = prop.portType || prop.type
      return portType && types.includes(portType)
    })
  }

  // 来源筛选（仅对参数单分区生效）
  const matchesSource = (node: NodeDefinition, source: 'all' | 'local' | 'cloud'): boolean => {
    if (source === 'all') return true
    const category = node.metadata.category
    if (category !== 'param_schema' && category !== 'workflow_template') return true

    const engineType = extractEngineType(node)
    if (source === 'local') {
      return engineType === 'comfyui' || engineType === 'local' || engineType === 'sdxl' || !engineType
    } else {
      return engineType === 'cloud' || engineType === 'cloud_image' || engineType === 'gpt_image'
    }
  }

  // provider 筛选（仅对云端参数单生效）
  const matchesProvider = (node: NodeDefinition, provider: string | null): boolean => {
    if (!provider) return true
    const category = node.metadata.category
    if (category !== 'param_schema' && category !== 'workflow_template') return true

    const nodeProvider = extractProvider(node)
    return nodeProvider === provider
  }

  // 🔧 性能优化：使用缓存避免重复计算
  const filteredNodesCache = ref<{ key: string; nodes: NodeDefinition[] }>({ key: '', nodes: [] })

  const filteredNodes = computed(() => {
    const cacheKey = JSON.stringify({
      query: searchQuery.value,
      dataTypes: selectedDataTypes.value,
      source: selectedSource.value,
      provider: selectedProvider.value,
      nodesLength: availableNodes.value.length
    })

    if (filteredNodesCache.value.key === cacheKey) {
      return filteredNodesCache.value.nodes
    }

    const result = availableNodes.value.filter(node => {
      return (
        matchesQuery(node, searchQuery.value) &&
        matchesDataTypes(node, selectedDataTypes.value) &&
        matchesSource(node, selectedSource.value) &&
        matchesProvider(node, selectedProvider.value)
      )
    })

    filteredNodesCache.value = { key: cacheKey, nodes: result }
    return result
  })

  // 🔧 性能优化：分组逻辑缓存
  const sectionsCache = ref<{ key: string; sections: PaletteSection[] }>({ key: '', sections: [] })

  // 分组逻辑
  const sections = computed<PaletteSection[]>(() => {
    const nodes = filteredNodes.value

    // 生成缓存键（包含所有影响分组的因素）
    const cacheKey = JSON.stringify({
      nodesLength: nodes.length,
      nodesHash: nodes.map(n => n.type).join(','),
      collapsed: collapsedSections.value,
      customGroups: customPalette.customGroups.value.map(g => g.key).join(',')
    })

    if (sectionsCache.value.key === cacheKey) {
      return sectionsCache.value.sections
    }

    // 🆕 先把用户 assign 到自定义分组的节点摘出来
    const customBuckets = new Map<string, NodeDefinition[]>()
    const remainingNodes: NodeDefinition[] = []

    nodes.forEach(node => {
      const groupKey = customPalette.getAssignment(node.type)
      if (groupKey) {
        if (!customBuckets.has(groupKey)) customBuckets.set(groupKey, [])
        customBuckets.get(groupKey)!.push(node)
      } else {
        remainingNodes.push(node)
      }
    })

    // 三大一级分区
    const builtinSection: PaletteSection = {
      key: 'builtin',
      name: customPalette.getSectionName('builtin', '参数 IO 节点'),
      icon: 'Package',
      color: '#06b6d4', // 青色
      order: 1,
      nodes: [],
      subSections: [],
      collapsed: collapsedSections.value['builtin'] ?? false,
      count: 0,
      isSystem: true,
    }

    const pluginSection: PaletteSection = {
      key: 'plugin',
      name: customPalette.getSectionName('plugin', '插件节点'),
      icon: 'Puzzle',
      color: '#ec4899', // 洋红
      order: 2,
      nodes: [],
      subSections: [],
      collapsed: collapsedSections.value['plugin'] ?? false,
      count: 0,
      isSystem: true,
    }

    const paramSchemaSection: PaletteSection = {
      key: 'param_schema',
      name: customPalette.getSectionName('param_schema', '参数单节点'),
      icon: 'FileText',
      color: '#f59e0b', // 琥珀
      order: 3,
      nodes: [],
      subSections: [],
      collapsed: collapsedSections.value['param_schema'] ?? false,
      count: 0,
      isSystem: true,
    }

    // 分类节点（仅处理未被 assign 的节点）
    const builtinNodes: NodeDefinition[] = []
    const pluginNodes: NodeDefinition[] = []
    const paramSchemaNodes: NodeDefinition[] = []

    remainingNodes.forEach(node => {
      const category = node.metadata.category
      if (category === 'builtin') {
        builtinNodes.push(node)
      } else if (category === 'plugin') {
        pluginNodes.push(node)
      } else if (category === 'param_schema' || category === 'workflow_template') {
        paramSchemaNodes.push(node)
      }
    })

    // 1. 构建 builtin 分区（输入/输出二级）
    const inputNodes = builtinNodes.filter(n => {
      const name = n.metadata.name.toLowerCase()
      const type = n.type.toLowerCase()
      return (name.includes('input') || type.includes('input')) &&
             !name.includes('output') && !type.includes('output')
    })

    const outputNodes = builtinNodes.filter(n => {
      const name = n.metadata.name.toLowerCase()
      const type = n.type.toLowerCase()
      return (name.includes('output') || type.includes('output')) &&
             !name.includes('input') && !type.includes('input')
    })

    const otherBuiltinNodes = builtinNodes.filter(n => {
      const name = n.metadata.name.toLowerCase()
      const type = n.type.toLowerCase()
      const hasInput = name.includes('input') || type.includes('input')
      const hasOutput = name.includes('output') || type.includes('output')
      return !hasInput && !hasOutput
    })

    if (inputNodes.length > 0) {
      const inputCustomSubs = buildCustomSubSections('builtin.input')
      const inputCustomCount = inputCustomSubs.reduce((sum, s) => sum + s.count, 0)
      builtinSection.subSections.push({
        key: 'builtin.input',
        name: '输入 (Input)',
        icon: 'ArrowDownToLine',
        order: 1,
        nodes: inputNodes.map(n => ({
          definition: n,
          displayName: n.metadata.displayName,
          description: n.metadata.description,
          icon: n.metadata.icon || 'Package',
          provider: extractProvider(n) || undefined,
          engineType: extractEngineType(n) || undefined,
        })),
        subSections: inputCustomSubs,
        collapsed: collapsedSections.value['builtin.input'] ?? false,
        count: inputNodes.length + inputCustomCount,
      })
    }

    if (outputNodes.length > 0) {
      const outputCustomSubs = buildCustomSubSections('builtin.output')
      const outputCustomCount = outputCustomSubs.reduce((sum, s) => sum + s.count, 0)
      builtinSection.subSections.push({
        key: 'builtin.output',
        name: '输出 (Output)',
        icon: 'ArrowUpFromLine',
        order: 2,
        nodes: outputNodes.map(n => ({
          definition: n,
          displayName: n.metadata.displayName,
          description: n.metadata.description,
          icon: n.metadata.icon || 'Package',
          provider: extractProvider(n) || undefined,
          engineType: extractEngineType(n) || undefined,
        })),
        subSections: outputCustomSubs,
        collapsed: collapsedSections.value['builtin.output'] ?? false,
        count: outputNodes.length + outputCustomCount,
      })
    }

    if (otherBuiltinNodes.length > 0) {
      builtinSection.nodes = otherBuiltinNodes.map(n => ({
        definition: n,
        displayName: n.metadata.displayName,
        description: n.metadata.description,
        icon: n.metadata.icon || 'Package',
        provider: extractProvider(n) || undefined,
        engineType: extractEngineType(n) || undefined,
      }))
    }

    // 添加用户自定义子分组
    const builtinCustomSubs = buildCustomSubSections('builtin')
    builtinSection.subSections.push(...builtinCustomSubs)
    const builtinCustomCount = builtinCustomSubs.reduce((sum, s) => sum + s.count, 0)
    builtinSection.count = builtinNodes.length + builtinCustomCount

    // 2. 构建 plugin 分区（按领域 tag 分组）
    const pluginByDomain = new Map<string, NodeDefinition[]>()
    const assignedPlugins = new Set<string>()

    pluginNodes.forEach(node => {
      if (assignedPlugins.has(node.type)) return // 防止多 tag 重复

      // 匹配第一个命中的领域
      let matched = false
      for (const group of PLUGIN_DOMAIN_GROUPS) {
        if (group.key === 'other') continue
        if (node.metadata.tags.some(tag => group.tags.includes(tag))) {
          if (!pluginByDomain.has(group.key)) pluginByDomain.set(group.key, [])
          pluginByDomain.get(group.key)!.push(node)
          assignedPlugins.add(node.type)
          matched = true
          break
        }
      }

      // 未匹配到任何领域 → 归入"其他"
      if (!matched) {
        if (!pluginByDomain.has('other')) pluginByDomain.set('other', [])
        pluginByDomain.get('other')!.push(node)
        assignedPlugins.add(node.type)
      }
    })

    // 递归构建嵌套子分组（用于带 children 的领域分组）
    function buildNestedPluginSubSections(
      group: DomainGroup,
      nodes: NodeDefinition[],
      parentKey: string,
    ): PaletteSubSection[] {
      if (nodes.length === 0) return []

      const assigned = new Set<string>()
      const childSubSections: PaletteSubSection[] = []

      if (group.children && group.children.length > 0) {
        for (const child of group.children) {
          const matched = nodes.filter(n => {
            if (assigned.has(n.type)) return false
            return n.metadata.tags.some(tag => child.tags.includes(tag))
          })
          if (matched.length > 0) {
            matched.forEach(n => assigned.add(n.type))
            const childKey = `${parentKey}.${child.key}`
            childSubSections.push(...buildNestedPluginSubSections(child, matched, childKey))
          }
        }
      }

      // 未匹配到子分组的节点留在当前层级
      const remaining = nodes.filter(n => !assigned.has(n.type))
      const childCount = childSubSections.reduce((sum, s) => sum + s.count, 0)

      // 注入自定义子分组
      const domainCustomSubs = buildCustomSubSections(parentKey)
      const domainCustomCount = domainCustomSubs.reduce((sum, s) => sum + s.count, 0)
      childSubSections.push(...domainCustomSubs)

      return [{
        key: parentKey,
        name: group.name,
        icon: group.icon,
        order: group.order,
        nodes: remaining.map(n => ({
          definition: n,
          displayName: n.metadata.displayName,
          description: n.metadata.description,
          icon: n.metadata.icon || 'Puzzle',
          provider: extractProvider(n) || undefined,
          engineType: extractEngineType(n) || undefined,
        })),
        subSections: childSubSections,
        collapsed: collapsedSections.value[parentKey] ?? false,
        count: remaining.length + childCount + domainCustomCount,
      }]
    }

    PLUGIN_DOMAIN_GROUPS.forEach(group => {
      const domainNodes = pluginByDomain.get(group.key) || []
      if (domainNodes.length > 0) {
        if (group.children && group.children.length > 0) {
          // 带子分组的领域：递归构建嵌套层级
          pluginSection.subSections.push(...buildNestedPluginSubSections(
            group, domainNodes, `plugin.${group.key}`,
          ))
        } else {
          // 平铺分组（原有逻辑）
          const domainCustomSubs = buildCustomSubSections(`plugin.${group.key}`)
          const domainCustomCount = domainCustomSubs.reduce((sum, s) => sum + s.count, 0)
          pluginSection.subSections.push({
            key: `plugin.${group.key}`,
            name: group.name,
            icon: group.icon,
            order: group.order,
            nodes: domainNodes.map(n => ({
              definition: n,
              displayName: n.metadata.displayName,
              description: n.metadata.description,
              icon: n.metadata.icon || 'Puzzle',
              provider: extractProvider(n) || undefined,
              engineType: extractEngineType(n) || undefined,
            })),
            subSections: domainCustomSubs,
            collapsed: collapsedSections.value[`plugin.${group.key}`] ?? false,
            count: domainNodes.length + domainCustomCount,
          })
        }
      }
    })

    pluginSection.subSections.sort((a, b) => a.order - b.order)
    // 添加用户自定义子分组
    const pluginCustomSubs = buildCustomSubSections('plugin')
    pluginSection.subSections.push(...pluginCustomSubs)
    const pluginCustomCount = pluginCustomSubs.reduce((sum, s) => sum + s.count, 0)
    pluginSection.count = pluginNodes.length + pluginCustomCount

    // 3. 构建参数单分区（本地/云端 → provider）
    const localParamNodes = paramSchemaNodes.filter(n => {
      const engineType = extractEngineType(n)
      return engineType === 'comfyui' || engineType === 'local' || engineType === 'sdxl' || !engineType
    })

    const cloudParamNodes = paramSchemaNodes.filter(n => {
      const engineType = extractEngineType(n)
      return engineType === 'cloud' || engineType === 'cloud_image' || engineType === 'gpt_image'
    })

    // 本地参数单二级
    const localSubSection: PaletteSubSection = {
      key: 'param_schema.local',
      name: '本地参数单',
      icon: 'HardDrive',
      order: 1,
      nodes: [],
      subSections: [],
      collapsed: collapsedSections.value['param_schema.local'] ?? false,
      count: localParamNodes.length,
    }

    // 本地参数单 → 通用参数单 + 工作流模板
    const workflowTemplates = localParamNodes.filter(n => n.metadata.category === 'workflow_template')
    const generalParams = localParamNodes.filter(n => n.metadata.category === 'param_schema')

    if (generalParams.length > 0) {
      localSubSection.nodes = generalParams.map(n => ({
        definition: n,
        displayName: n.metadata.displayName,
        description: n.metadata.description,
        icon: n.metadata.icon || 'FileText',
        provider: extractProvider(n) || undefined,
        engineType: extractEngineType(n) || undefined,
      }))
    }

    if (workflowTemplates.length > 0) {
      const wfCustomSubs = buildCustomSubSections('param_schema.local.workflow_template')
      const wfCustomCount = wfCustomSubs.reduce((sum, s) => sum + s.count, 0)
      localSubSection.subSections.push({
        key: 'param_schema.local.workflow_template',
        name: '工作流模板',
        icon: 'Workflow',
        order: 1,
        nodes: workflowTemplates.map(n => ({
          definition: n,
          displayName: n.metadata.displayName,
          description: n.metadata.description,
          icon: n.metadata.icon || 'Workflow',
          provider: extractProvider(n) || undefined,
          engineType: extractEngineType(n) || undefined,
        })),
        subSections: wfCustomSubs,
        collapsed: collapsedSections.value['param_schema.local.workflow_template'] ?? false,
        count: workflowTemplates.length + wfCustomCount,
      })
    }

    // 注入 param_schema.local 的自定义子分组
    const localCustomSubs = buildCustomSubSections('param_schema.local')
    const localCustomCount = localCustomSubs.reduce((sum, s) => sum + s.count, 0)
    localSubSection.subSections.push(...localCustomSubs)
    localSubSection.count += localCustomCount

    paramSchemaSection.subSections.push(localSubSection)

    // 云端参数单二级
    const cloudSubSection: PaletteSubSection = {
      key: 'param_schema.cloud',
      name: '云端参数单',
      icon: 'Cloud',
      order: 2,
      nodes: [],
      subSections: [],
      collapsed: collapsedSections.value['param_schema.cloud'] ?? false,
      count: cloudParamNodes.length,
    }

    // 按 provider 分组
    const cloudByProvider = new Map<string, NodeDefinition[]>()
    cloudParamNodes.forEach(node => {
      const provider = extractProvider(node) || 'other'
      if (!cloudByProvider.has(provider)) cloudByProvider.set(provider, [])
      cloudByProvider.get(provider)!.push(node)
    })

    // 按 CLOUD_PROVIDER_META 顺序 + 其他
    const sortedProviders = Array.from(cloudByProvider.keys()).sort((a, b) => {
      const orderA = CLOUD_PROVIDER_META[a]?.order ?? 999
      const orderB = CLOUD_PROVIDER_META[b]?.order ?? 999
      return orderA - orderB
    })

    sortedProviders.forEach(provider => {
      const providerNodes = cloudByProvider.get(provider)!
      const meta = CLOUD_PROVIDER_META[provider] || { name: provider, icon: 'Cloud', order: 999 }
      const provCustomSubs = buildCustomSubSections(`param_schema.cloud.${provider}`)
      const provCustomCount = provCustomSubs.reduce((sum, s) => sum + s.count, 0)

      cloudSubSection.subSections.push({
        key: `param_schema.cloud.${provider}`,
        name: meta.name,
        icon: meta.icon,
        order: meta.order,
        nodes: providerNodes.map(n => ({
          definition: n,
          displayName: n.metadata.displayName,
          description: n.metadata.description,
          icon: n.metadata.icon || 'FileText',
          provider: extractProvider(n) || undefined,
          engineType: extractEngineType(n) || undefined,
        })),
        subSections: provCustomSubs,
        collapsed: collapsedSections.value[`param_schema.cloud.${provider}`] ?? false,
        count: providerNodes.length + provCustomCount,
      })
    })

    // 注入 param_schema.cloud 的自定义子分组
    const cloudCustomSubs = buildCustomSubSections('param_schema.cloud')
    const cloudCustomCount = cloudCustomSubs.reduce((sum, s) => sum + s.count, 0)
    cloudSubSection.subSections.push(...cloudCustomSubs)
    cloudSubSection.count += cloudCustomCount

    paramSchemaSection.subSections.push(cloudSubSection)
    // 添加用户自定义子分组
    const paramCustomSubs = buildCustomSubSections('param_schema')
    paramSchemaSection.subSections.push(...paramCustomSubs)
    const paramCustomCount = paramCustomSubs.reduce((sum, s) => sum + s.count, 0)
    paramSchemaSection.count = paramSchemaNodes.length + paramCustomCount

    // 🆕 构建自定义分组树（排在系统分组前，支持嵌套）
    function buildCustomSubSections(parentKey: string): PaletteSubSection[] {
      const children = customPalette.getChildGroups(parentKey)
      return children.map((child, idx) => {
        const childNodes = customBuckets.get(child.key) || []
        const childSubs = buildCustomSubSections(child.key)
        const childSubCount = childSubs.reduce((sum, s) => sum + s.count, 0)
        return {
          key: child.key,
          name: child.name,
          icon: child.icon || 'Folder',
          order: child.order,
          nodes: childNodes.map(n => ({
            definition: n,
            displayName: n.metadata.displayName,
            description: n.metadata.description,
            icon: n.metadata.icon || 'Folder',
            provider: extractProvider(n) || undefined,
            engineType: extractEngineType(n) || undefined,
          })),
          subSections: childSubs,
          collapsed: collapsedSections.value[child.key] ?? false,
          count: childNodes.length + childSubCount,
          isCustom: true,
        }
      })
    }

    const topLevelGroups = customPalette.customGroups.value.filter(g => !g.parentKey)
    const customSections: PaletteSection[] = topLevelGroups.map((group, idx) => {
      const bucketNodes = customBuckets.get(group.key) || []
      const subs = buildCustomSubSections(group.key)
      const subCount = subs.reduce((sum, s) => sum + s.count, 0)
      return {
        key: group.key,
        name: group.name,
        icon: group.icon || 'Folder',
        color: group.color,
        order: -1000 + idx,
        nodes: bucketNodes.map(n => ({
          definition: n,
          displayName: n.metadata.displayName,
          description: n.metadata.description,
          icon: n.metadata.icon || 'Folder',
          provider: extractProvider(n) || undefined,
          engineType: extractEngineType(n) || undefined,
        })),
        subSections: subs,
        collapsed: collapsedSections.value[group.key] ?? false,
        count: bucketNodes.length + subCount,
        isCustom: true,
      }
    })

    const result = [...customSections, builtinSection, pluginSection, paramSchemaSection]

    // 🔧 更新缓存
    sectionsCache.value = { key: cacheKey, sections: result }

    return result
  })

  const toggleCollapsed = (path: string) => {
    collapsedSections.value = { ...collapsedSections.value, [path]: !collapsedSections.value[path] }
  }

  const pinRecent = (nodeType: string) => {
    const recent = [...recentNodeTypes.value]
    const index = recent.indexOf(nodeType)
    if (index > -1) recent.splice(index, 1)
    recent.unshift(nodeType)
    recentNodeTypes.value = recent.slice(0, 8)
  }

  // 初始化时加载状态
  loadFromStorage()

  return {
    searchQuery,
    selectedDataTypes,
    selectedSource,
    selectedProvider,
    recentNodeTypes,
    sections,
    toggleCollapsed,
    pinRecent,
    // 🆕 自定义分组接口
    customGroups: customPalette.customGroups,
    createGroup: customPalette.createGroup,
    createSubGroup: (parentKey: string, name: string) => customPalette.createGroup(name, parentKey),
    renameGroup: customPalette.renameGroup,
    deleteGroup: customPalette.deleteGroup,
    assignNode: customPalette.assignNode,
    renameSection: customPalette.renameSection,
    resetSectionName: customPalette.resetSectionName,
    isCustomGroupKey: customPalette.isCustomGroupKey,
  }
}
