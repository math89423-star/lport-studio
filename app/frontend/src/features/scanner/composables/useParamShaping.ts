import { ref, computed, type Ref } from 'vue'
import type { WorkflowJSON } from '../types'
import { useNotify } from '@/composables/useNotify'

/**
 * 参数重塑相关的数据状态和计算逻辑
 * hidden 标记直接存储在每个 param 对象上（param.hidden = true/false）
 */
export function useParamShaping(uploadedWorkflow: Ref<WorkflowJSON | null>) {
  const notify = useNotify()
  const exposedParams = ref<any[]>([])
  const topologicalOrder = ref<string[]>([])
  const highlightedNodeId = ref<string | null>(null)
  const selectedNodeId = ref<string | null>(null)

  // hiddenParams 改为 computed，从 exposedParams 中过滤
  const hiddenParams = computed(() =>
    exposedParams.value.filter(p => p.hidden === true)
  )

  // 按拓扑排序的可见参数
  const sortedExposedParams = computed(() => {
    if (!exposedParams.value || exposedParams.value.length === 0) return []

    const visibleParams = exposedParams.value.filter(p => !p.hidden)

    if (!topologicalOrder.value || topologicalOrder.value.length === 0) return visibleParams

    const orderMap = new Map<string, number>()
    topologicalOrder.value.forEach((nodeId, index) => {
      orderMap.set(nodeId, index)
    })

    return [...visibleParams].sort((a, b) => {
      const nodeIdA = a.inject?.[0]?.node_id
      const nodeIdB = b.inject?.[0]?.node_id
      const orderA = nodeIdA ? (orderMap.get(nodeIdA) ?? 999) : 999
      const orderB = nodeIdB ? (orderMap.get(nodeIdB) ?? 999) : 999
      return orderA - orderB
    })
  })

  // 按节点分组（包含所有参数，标记 isHidden）
  const groupedParams = computed(() => {
    if (!exposedParams.value || exposedParams.value.length === 0) return []

    const groups = new Map<string, any[]>()

    exposedParams.value.forEach(param => {
      const nodeId = param.inject?.[0]?.node_id || 'unknown'
      if (!groups.has(nodeId)) {
        groups.set(nodeId, [])
      }
      groups.get(nodeId)!.push({ ...param, isHidden: !!param.hidden })
    })

    const result: Array<{ nodeId: string; nodeName: string; params: any[] }> = []

    if (topologicalOrder.value && topologicalOrder.value.length > 0) {
      topologicalOrder.value.forEach(nodeId => {
        if (groups.has(nodeId)) {
          const node = uploadedWorkflow.value?.[nodeId]
          result.push({
            nodeId,
            nodeName: node?.class_type || `节点 ${nodeId}`,
            params: groups.get(nodeId)!
          })
        }
      })
    }

    groups.forEach((params, nodeId) => {
      if (!result.some(g => g.nodeId === nodeId)) {
        const node = uploadedWorkflow.value?.[nodeId]
        result.push({
          nodeId,
          nodeName: node?.class_type || `节点 ${nodeId}`,
          params
        })
      }
    })

    return result
  })

  const selectedNodeParams = computed(() => {
    if (!selectedNodeId.value) return []
    return exposedParams.value.filter(param =>
      param.inject?.some((inj: any) => inj.node_id === selectedNodeId.value)
    )
  })

  const selectedNodeVisibleParams = computed(() => {
    return selectedNodeParams.value.filter(p => !p.hidden)
  })

  const selectedNodeHiddenParams = computed(() => {
    return selectedNodeParams.value.filter(p => p.hidden === true)
  })

  const selectedNodeInfo = computed(() => {
    if (!selectedNodeId.value || !uploadedWorkflow.value) return null
    const node = uploadedWorkflow.value[selectedNodeId.value]
    if (!node) return null
    return {
      id: selectedNodeId.value,
      class_type: node.class_type,
      inputs: node.inputs
    }
  })

  // ---- 操作函数 ----

  async function hideParam(index: number) {
    const param = sortedExposedParams.value[index]
    if (!param) return

    const nodeId = param.inject?.[0]?.node_id || 'N/A'
    const confirmed = await notify.confirm(
      '确认隐藏参数',
      `确定要隐藏参数 "${param.label}" (节点 #${nodeId}) 吗？\n\n隐藏后可以通过"显示隐藏参数"重新显示。`
    )
    if (!confirmed) return

    const target = exposedParams.value.find(p => p.key === param.key)
    if (target) target.hidden = true
    notify.success('参数已隐藏')
  }

  async function hideParamByKey(key: string) {
    const param = exposedParams.value.find(p => p.key === key)
    if (!param) return

    const nodeId = param.inject?.[0]?.node_id || 'N/A'
    const confirmed = await notify.confirm(
      '确认隐藏参数',
      `确定要隐藏参数 "${param.label}" (节点 #${nodeId}) 吗？\n\n隐藏后可以通过"显示隐藏参数"重新显示。`
    )
    if (!confirmed) return
    param.hidden = true
    notify.success('参数已隐藏')
  }

  function showHiddenParam(param: any) {
    const target = exposedParams.value.find(p => p.key === param.key)
    if (target) target.hidden = false
  }

  async function showAllHiddenParams() {
    if (hiddenParams.value.length === 0) {
      notify.info('没有隐藏的参数')
      return
    }
    const confirmed = await notify.confirm(
      '显示全部隐藏参数',
      `确定要显示所有 ${hiddenParams.value.length} 个隐藏的参数吗？`
    )
    if (confirmed) {
      exposedParams.value.forEach(p => { p.hidden = false })
      notify.success(`已显示 ${hiddenParams.value.length} 个参数`)
    }
  }

  async function hideAllNodeParams() {
    if (!selectedNodeId.value || selectedNodeVisibleParams.value.length === 0) {
      notify.info('该节点没有可隐藏的参数')
      return
    }
    const confirmed = await notify.confirm(
      '隐藏节点全部参数',
      `确定要隐藏节点 #${selectedNodeId.value} 的所有 ${selectedNodeVisibleParams.value.length} 个参数吗？`
    )
    if (confirmed) {
      selectedNodeVisibleParams.value.forEach(param => {
        const target = exposedParams.value.find(p => p.key === param.key)
        if (target) target.hidden = true
      })
      notify.success(`已隐藏 ${selectedNodeVisibleParams.value.length} 个参数`)
    }
  }

  async function showAllNodeParams() {
    if (!selectedNodeId.value || selectedNodeHiddenParams.value.length === 0) {
      notify.info('该节点没有隐藏的参数')
      return
    }
    const confirmed = await notify.confirm(
      '显示节点全部隐藏参数',
      `确定要显示节点 #${selectedNodeId.value} 的所有 ${selectedNodeHiddenParams.value.length} 个隐藏参数吗？`
    )
    if (confirmed) {
      selectedNodeHiddenParams.value.forEach(param => {
        const target = exposedParams.value.find(p => p.key === param.key)
        if (target) target.hidden = false
      })
      notify.success(`已显示 ${selectedNodeHiddenParams.value.length} 个参数`)
    }
  }

  function addParam() {
    exposedParams.value.push({
      key: '',
      label: '',
      type: 'text',
      default: '',
      hidden: false,
      inject: []
    })
  }

  function toggleLockParam(param: any) {
    const target = exposedParams.value.find(p => p.key === param.key)
    if (!target) return
    target.locked = !target.locked
  }

  function handleParamClick(param: any) {
    const nodeId = param.inject?.[0]?.node_id
    if (nodeId) {
      selectedNodeId.value = nodeId
      highlightedNodeId.value = nodeId
    }
  }

  function handleNodeClick(event: any) {
    const nodeId = event.node?.id
    if (nodeId) {
      selectedNodeId.value = nodeId
      highlightedNodeId.value = nodeId
      const paramElement = document.querySelector(`[data-node-id="${nodeId}"]`)
      if (paramElement) {
        paramElement.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
    }
  }

  function highlightNode(nodeId: string) {
    highlightedNodeId.value = nodeId
  }

  return {
    exposedParams,
    hiddenParams,
    topologicalOrder,
    highlightedNodeId,
    selectedNodeId,

    sortedExposedParams,
    groupedParams,
    selectedNodeParams,
    selectedNodeVisibleParams,
    selectedNodeHiddenParams,
    selectedNodeInfo,

    hideParam,
    hideParamByKey,
    showHiddenParam,
    showAllHiddenParams,
    hideAllNodeParams,
    showAllNodeParams,
    addParam,
    toggleLockParam,
    handleParamClick,
    handleNodeClick,
    highlightNode
  }
}
