/**
 * 管线编辑器 Composable
 */

import { ref, computed } from 'vue'
import { useVueFlow } from '@vue-flow/core'
import type { NodeDefinition, PipelineNode, PipelineEdge, ExecuteResult } from '../types'
import { BUILTIN_NODES } from '../constants/builtinNodes'
import { fetchPlugins } from '../api/pipelineApi'

export function usePipeline() {
  const { addNodes, addEdges, getNodes, getEdges, removeNodes, removeEdges, findNode, getSelectedNodes, getSelectedEdges, viewport } = useVueFlow()

  // 可用节点列表（内置 + 插件）
  const availableNodes = ref<NodeDefinition[]>([...BUILTIN_NODES])

  // 选中的节点
  const selectedNode = ref<PipelineNode | null>(null)

  // 执行结果
  const executionResult = ref<ExecuteResult | null>(null)

  // 执行中状态
  const isExecuting = ref(false)

  /**
   * 加载插件节点
   */
  async function loadPlugins() {
    try {
      const plugins = await fetchPlugins()

      // 前端 BUILTIN_NODES 的 type 集合，这些由前端硬编码 schema（含 UI hint 如 image_upload）
      const builtinTypes = new Set(BUILTIN_NODES.map(n => n.type))

      // 后端插件：剔除与内置同名者；尊重后端返回的 category（plugin / param_schema / workflow_template）
      const pluginNodes = plugins
        .filter(p => !builtinTypes.has(p.type))
        .map(plugin => ({
          ...plugin,
          metadata: {
            ...plugin.metadata,
            category: (plugin.metadata as any).category ?? 'plugin'
          }
        }))

      availableNodes.value = [...BUILTIN_NODES, ...pluginNodes]
      console.log('✅ 加载插件成功:', pluginNodes.length, '(过滤内置后)')
    } catch (error) {
      console.error('❌ 加载插件失败:', error)
    }
  }

  /**
   * 添加节点到画布
   */
  function addNodeToCanvas(nodeType: string, _position?: { x: number; y: number }) {
    const nodeDef = availableNodes.value.find(n => n.type === nodeType)
    if (!nodeDef) return

    // 如果提供了位置（粘贴/复制），使用该位置 + 微小抖动避免完全重叠
    // 否则计算视口中心
    let posX: number, posY: number
    const jitter = 10
    if (_position?.x != null && _position?.y != null) {
      posX = _position.x + (Math.random() - 0.5) * jitter
      posY = _position.y + (Math.random() - 0.5) * jitter
    } else {
      const vp = viewport.value
      const zoom = vp?.zoom ?? 1
      posX = -(vp?.x ?? 0) / zoom + (window.innerWidth * 0.5) / zoom
      posY = -(vp?.y ?? 0) / zoom + (window.innerHeight * 0.45) / zoom
      posX += Math.random() * 30 - 15
      posY += Math.random() * 30 - 15
    }

    const newNode: PipelineNode = {
      id: `${nodeType}-${Date.now()}`,
      type: nodeType,
      position: { x: posX, y: posY },
      data: {}
    }

    const requiredSet = new Set(nodeDef.inputSchema?.required ?? [])
    const paramConfig = nodeDef.parameterConfig ?? {}

    const inputs = Object.entries(nodeDef.inputSchema?.properties ?? {}).map(([name, schema]: [string, any]) => {
      // 🔧 特殊处理 comfyui_instance_id，强制设置为 instance 类型
      let portType = schema?.portType ?? schema?.type ?? 'any'
      if (name === 'comfyui_instance_id') {
        portType = 'instance'
      }

      return {
        name,
        type: schema?.type ?? 'any',
        portType,
        description: schema?.description ?? '',
        default: schema?.default,
        enum: schema?.enum,
        format: schema?.format,
        minimum: schema?.minimum,
        maximum: schema?.maximum,
        required: requiredSet.has(name),
        pinnable: paramConfig[name]?.pinnable ?? true,
        importance: paramConfig[name]?.importance ?? 5,
        defaultPinned: paramConfig[name]?.defaultPinned ?? false,
        // 分组 / 排序 / 来源 class_type / node_id 来自参数单 field（ParamSchemaPlugin 写入 json_schema_extra）
        group: schema?.group,
        displayOrder: schema?.displayOrder,
        classType: schema?.classType,
        nodeId: schema?.nodeId ?? ''
      }
    })
    // 按 displayOrder 稳定排序，保证节点卡片参数顺序 ≡ 源工作流数据流顺序
    inputs.sort((a, b) => {
      const aHas = typeof a.displayOrder === 'number'
      const bHas = typeof b.displayOrder === 'number'
      if (aHas && bHas) return (a.displayOrder as number) - (b.displayOrder as number)
      if (aHas) return -1
      if (bHas) return 1
      return 0
    })
    const outputs = Object.entries(nodeDef.outputSchema?.properties ?? {}).map(([name, schema]: [string, any]) => ({
      name,
      type: schema?.type ?? 'any',
      portType: schema?.portType ?? schema?.type ?? 'any',
      description: schema?.description ?? '',
      pinnable: schema?.pinnable ?? true,
      defaultPinned: schema?.defaultPinned ?? true,
    }))

    // 用 schema 的 default 预填 params
    const params: Record<string, any> = {}
    inputs.forEach(inp => {
      if (inp.default !== undefined) params[inp.name] = inp.default
    })

    // 初始化 pinnedParams（默认暴露的输入参数）
    const nodeRole = (nodeDef.metadata as any).role || 'process'
    const isIONode = /(input|output)/i.test(nodeType) && nodeDef.metadata.category === 'builtin'
    // 🔧 输入节点不应有输入端（避免套娃），故 pinnedParams 强制为空
    const pinnedParams: string[] = nodeRole === 'input'
      ? []
      : inputs.filter(inp => isIONode || inp.defaultPinned).map(inp => inp.name)

    // 初始化 pinnedOutputs（默认暴露的输出端口，对称于 pinnedParams）
    // 输出端口默认全部显示（defaultPinned=True），插件可设置 defaultPinned=False 隐藏调试端口
    // 🔧 输出节点不应有输出端（避免套娃），故 pinnedOutputs 强制为空
    const pinnedOutputs: string[] = nodeRole === 'output'
      ? []
      : outputs.filter(p => p.pinnable !== false && p.defaultPinned !== false).map(p => p.name)
    console.log(
      `[addNodeToCanvas:${nodeDef.metadata.displayName}]`,
      'outputs:', outputs.map((p: any) => `${p.name}(pinnable=${p.pinnable},defPin=${p.defaultPinned})`),
      'pinnedOutputs:', pinnedOutputs,
    )

    addNodes([{
      id: newNode.id,
      type: 'custom',
      position: newNode.position,
      data: {
        ...newNode.data,
        label: nodeDef.metadata.displayName,
        description: nodeDef.metadata.description,
        nodeType: nodeType,
        category: nodeDef.metadata.category,
        icon: nodeDef.metadata.icon,
        role: (nodeDef.metadata as any).role || 'process',
        workflowTemplateId: (nodeDef.metadata as any).workflowTemplateId || '',
        engineType: nodeDef.metadata.engineType || '',
        provider: nodeDef.metadata.provider || '',
        thumbnailUrl: nodeDef.metadata.thumbnailUrl || '',
        inputs,
        outputs,
        params,
        pinnedParams,
        pinnedOutputs,
        paramSources: {}
      }
    }])

    return newNode
  }

  /**
   * 复制节点（ComfyUI 风格：新节点偏移一点放置）
   */
  function duplicateNode(nodeId: string) {
    const source = findNode(nodeId)
    if (!source) return
    const nodeType = (source.data as any)?.nodeType || source.type
    const offsetPos = {
      x: (source.position?.x ?? 0) + 40,
      y: (source.position?.y ?? 0) + 40
    }
    const created = addNodeToCanvas(nodeType, offsetPos)
    if (created) {
      const next = findNode(created.id)
      if (next) {
        next.data = { ...next.data, params: { ...(source.data as any)?.params } }
      }
    }
  }

  /**
   * 复制子图：复制多节点及其内部连线
   * 只保留两端都在选中集内的连线，断开外部连线。
   */
  function duplicateSubgraph(selectedNodes: any[], allEdges: any[]) {
    const selectedIds = new Set(selectedNodes.map((n: any) => n.id))
    const internalEdges = allEdges.filter(
      (e: any) => selectedIds.has(e.source) && selectedIds.has(e.target)
    )

    // 生成新 ID
    const idMap: Record<string, string> = {}
    for (const n of selectedNodes) {
      idMap[n.id] = `${(n.data?.nodeType || n.type)}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
    }

    // 创建节点
    const created: any[] = []
    for (const n of selectedNodes) {
      const nodeType = n.data?.nodeType || n.type
      const newPos = { x: n.position.x + 40, y: n.position.y + 40 }
      const result = addNodeToCanvas(nodeType, newPos)
      if (result) {
        const next = findNode(result.id)
        if (next) {
          next.data = { ...next.data, params: { ...(n.data?.params || {}) } }
        }
        created.push({ oldId: n.id, newId: result.id })
      }
    }

    // 重映射连线
    const createdIdMap: Record<string, string> = {}
    for (const c of created) createdIdMap[c.oldId] = c.newId

    for (const edge of internalEdges) {
      const newSource = createdIdMap[edge.source]
      const newTarget = createdIdMap[edge.target]
      if (newSource && newTarget) {
        addEdges([{
          id: `e-${newSource}-${edge.sourceHandle ?? ''}-${newTarget}-${edge.targetHandle ?? ''}-${Date.now()}`,
          source: newSource,
          target: newTarget,
          sourceHandle: edge.sourceHandle ?? undefined,
          targetHandle: edge.targetHandle ?? undefined,
          type: 'smoothstep',
          animated: true,
        }])
      }
    }
  }

  /**
   * 删除节点（并连带其边）
   */
  function deleteNodes(ids: string[]) {
    if (!ids.length) return
    const edgeIds = (getEdges.value as any[])
      .filter(e => ids.includes(e.source) || ids.includes(e.target))
      .map(e => e.id)
    if (edgeIds.length) removeEdges(edgeIds)
    removeNodes(ids)
    if (selectedNode.value && ids.includes(selectedNode.value.id)) {
      selectedNode.value = null
    }
  }

  /**
   * 删除当前选中
   */
  function deleteSelected() {
    const nodeIds = (getSelectedNodes.value as any[]).map(n => n.id)
    const edgeIds = (getSelectedEdges.value as any[]).map(e => e.id)
    if (edgeIds.length) removeEdges(edgeIds)
    if (nodeIds.length) deleteNodes(nodeIds)
  }

  /**
   * 清空画布
   */
  function clearCanvas() {
    const nodes = getNodes.value
    const edges = getEdges.value
    removeNodes(nodes.map(n => n.id))
    removeEdges(edges.map(e => e.id))
    selectedNode.value = null
    executionResult.value = null
  }

  // 分类节点
  const builtinNodes = computed(() =>
    availableNodes.value.filter(n => n.metadata.category === 'builtin')
  )

  const pluginNodes = computed(() =>
    availableNodes.value.filter(n => n.metadata.category === 'plugin')
  )

  return {
    availableNodes,
    builtinNodes,
    pluginNodes,
    selectedNode,
    executionResult,
    isExecuting,
    loadPlugins,
    addNodeToCanvas,
    duplicateNode,
    duplicateSubgraph,
    deleteNodes,
    deleteSelected,
    clearCanvas
  }
}
