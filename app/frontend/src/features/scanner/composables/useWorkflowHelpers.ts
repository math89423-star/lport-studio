import { computed, type Ref } from 'vue'

/**
 * 工作流辅助函数
 * 负责节点排序、状态判断、参数格式化等工具方法
 */
export function useWorkflowHelpers(
  uploadedWorkflow: Ref<any>,
  exposedParams: Ref<any[]>,
  topologicalOrder: Ref<string[]>,
  selectedProbe: Ref<number | null>,
  probes: Ref<any[]>
) {
  /**
   * 获取按拓扑顺序排列的节点列表
   */
  const sortedNodes = computed(() => {
    if (!uploadedWorkflow.value) {
      console.log('❌ sortedNodes: uploadedWorkflow 为空')
      return []
    }

    console.log('📊 sortedNodes 计算:', {
      hasWorkflow: !!uploadedWorkflow.value,
      topologicalOrderLength: topologicalOrder.value.length,
      workflowKeys: Object.keys(uploadedWorkflow.value)
    })

    // 如果有拓扑排序，按拓扑顺序排列
    if (topologicalOrder.value.length > 0) {
      const nodes = topologicalOrder.value
        .map(nodeId => {
          const node = uploadedWorkflow.value![nodeId]
          if (!node) {
            console.warn(`⚠️ 节点 ${nodeId} 在 workflow 中不存在`)
            return null
          }
          return {
            id: nodeId,
            ...node
          }
        })
        .filter(node => node !== null)

      console.log('✅ 按拓扑顺序返回节点:', nodes.length)
      return nodes
    }

    // 如果没有拓扑排序，按节点 ID 排序显示所有节点
    const allNodes = Object.entries(uploadedWorkflow.value)
      .map(([nodeId, node]) => ({
        id: nodeId,
        ...(node as Record<string, any>)
      }))
      .sort((a, b) => parseInt(a.id) - parseInt(b.id))

    console.log('✅ 按 ID 顺序返回所有节点:', allNodes.length)
    return allNodes
  })

  /**
   * 获取当前选中探针的状态
   */
  function getSelectedProbeStatus() {
    if (!selectedProbe.value) return 'unknown'
    const probe = probes.value.find(p => p.id === selectedProbe.value)
    if (!probe) return 'unknown'
    if (probe.is_healthy === true) return 'online'
    if (probe.is_healthy === false) return 'offline'
    return 'unknown'
  }

  /**
   * 判断节点是否有暴露的参数
   */
  function isNodeExposed(nodeId: string) {
    return exposedParams.value.some(param => {
      // inject 是数组，检查是否有任何注入点指向该节点
      return param.inject?.some((inj: any) => inj.node_id === nodeId)
    })
  }

  /**
   * 判断参数是否被暴露
   */
  function isParamExposed(nodeId: string, paramKey: string) {
    return exposedParams.value.some(param => {
      // 检查 inject 数组中是否有匹配的节点和字段
      return param.inject?.some((inj: any) =>
        inj.node_id === nodeId && inj.field === paramKey
      )
    })
  }

  /**
   * 格式化参数值显示
   */
  function formatParamValue(value: any) {
    if (Array.isArray(value)) {
      if (value.length === 2 && typeof value[0] === 'string') {
        return `← 节点 ${value[0]}`
      }
      return JSON.stringify(value)
    }
    if (typeof value === 'object') {
      return JSON.stringify(value)
    }
    if (typeof value === 'string' && value.length > 50) {
      return value.substring(0, 50) + '...'
    }
    return String(value)
  }

  return {
    // 计算属性
    sortedNodes,

    // 方法
    getSelectedProbeStatus,
    isNodeExposed,
    isParamExposed,
    formatParamValue
  }
}
