// Vue Flow 计算属性 — shared component for workflow topology visualization
import { computed } from 'vue'

/** 获取节点类型的颜色 */
export function getNodeColor(classType: string): string {
  if (classType.includes('Checkpoint') || classType.includes('Loader')) return '#4a90e2'
  if (classType.includes('CLIP') || classType.includes('Text')) return '#9b59b6'
  if (classType.includes('Sampler') || classType.includes('KSampler')) return '#e74c3c'
  if (classType.includes('VAE')) return '#f39c12'
  if (classType.includes('Image')) return '#1abc9c'
  if (classType.includes('Save')) return '#27ae60'
  if (classType.includes('Lora') || classType.includes('LoRA')) return '#e67e22'
  if (classType.includes('ControlNet')) return '#8e44ad'
  if (classType.includes('Upscale')) return '#16a085'
  return '#34495e'
}

/** 获取节点图标（lucide 组件名） */
export function getNodeIcon(classType: string): string {
  if (classType.includes('Checkpoint') || classType.includes('Loader')) return 'Package'
  if (classType.includes('CLIP') || classType.includes('Text')) return 'Type'
  if (classType.includes('Sampler') || classType.includes('KSampler')) return 'Shuffle'
  if (classType.includes('VAE')) return 'RefreshCw'
  if (classType.includes('Image')) return 'Image'
  if (classType.includes('Save')) return 'Download'
  if (classType.includes('Lora') || classType.includes('LoRA')) return 'Palette'
  if (classType.includes('ControlNet')) return 'Gamepad2'
  if (classType.includes('Upscale')) return 'ZoomIn'
  return 'Cog'
}

/** 拓扑排序布局算法 */
export function layoutNodes(workflow: any): Map<string, { x: number; y: number }> {
  const positions = new Map<string, { x: number; y: number }>()

  // 1. 构建依赖图
  const dependencies = new Map<string, Set<string>>()
  const dependents = new Map<string, Set<string>>()

  Object.entries(workflow).forEach(([nodeId, node]: [string, any]) => {
    if (!node || typeof node !== 'object') return

    dependencies.set(nodeId, new Set())
    if (!dependents.has(nodeId)) {
      dependents.set(nodeId, new Set())
    }

    if (node.inputs) {
      Object.values(node.inputs).forEach((inputValue: any) => {
        if (Array.isArray(inputValue) && inputValue.length === 2) {
          const sourceNodeId = String(inputValue[0])
          dependencies.get(nodeId)!.add(sourceNodeId)

          if (!dependents.has(sourceNodeId)) {
            dependents.set(sourceNodeId, new Set())
          }
          dependents.get(sourceNodeId)!.add(nodeId)
        }
      })
    }
  })

  // 2. 计算每个节点的层级
  const levels = new Map<string, number>()
  const visited = new Set<string>()

  function calculateLevel(nodeId: string): number {
    if (levels.has(nodeId)) return levels.get(nodeId)!
    if (visited.has(nodeId)) return 0

    visited.add(nodeId)

    const deps = dependencies.get(nodeId)
    if (!deps || deps.size === 0) {
      levels.set(nodeId, 0)
      return 0
    }

    let maxLevel = 0
    deps.forEach(depId => {
      const depLevel = calculateLevel(depId)
      maxLevel = Math.max(maxLevel, depLevel + 1)
    })

    levels.set(nodeId, maxLevel)
    return maxLevel
  }

  Object.keys(workflow).forEach(nodeId => calculateLevel(nodeId))

  // 3. 按层级分组
  const levelGroups = new Map<number, string[]>()
  levels.forEach((level, nodeId) => {
    if (!levelGroups.has(level)) {
      levelGroups.set(level, [])
    }
    levelGroups.get(level)!.push(nodeId)
  })

  // 4. 计算位置
  const HORIZONTAL_SPACING = 300
  const VERTICAL_SPACING = 100

  levelGroups.forEach((nodeIds, level) => {
    nodeIds.forEach((nodeId, index) => {
      positions.set(nodeId, {
        x: level * HORIZONTAL_SPACING,
        y: index * VERTICAL_SPACING
      })
    })
  })

  return positions
}

export function useFlowData(uploadedWorkflow: any, exposedParams: any, hiddenParams: any) {
  const flowNodes = computed(() => {
    if (!uploadedWorkflow.value) return []

    const positions = layoutNodes(uploadedWorkflow.value)
    const nodes: any[] = []

    Object.entries(uploadedWorkflow.value).forEach(([nodeId, node]: [string, any]) => {
      if (!node || typeof node !== 'object' || !node.class_type) {
        return
      }

      const position = positions.get(nodeId) || { x: 0, y: 0 }

      // 检查该节点是否有已暴露的参数
      const hasExposedParams = exposedParams.value.some((param: any) =>
        param.inject?.some((inj: any) => inj.node_id === nodeId)
      )

      // 检查该节点的所有参数是否都被隐藏
      const nodeParams = exposedParams.value.filter((param: any) =>
        param.inject?.some((inj: any) => inj.node_id === nodeId)
      )

      const allParamsHidden = nodeParams.length > 0 && nodeParams.every((param: any) =>
        param.hidden === true
      )

      const nodeColor = getNodeColor(node.class_type)
      const nodeIcon = getNodeIcon(node.class_type)
      const nodeTitle = node._meta?.title || node.class_type

      nodes.push({
        id: nodeId,
        type: 'custom',
        position,
        data: {
          label: nodeTitle,
          nodeId,
          classType: node.class_type,
          icon: nodeIcon,
          hasExposedParams,
          allParamsHidden
        }
      })
    })

    return nodes
  })

  const flowEdges = computed(() => {
    if (!uploadedWorkflow.value) return []

    const edges: any[] = []

    Object.entries(uploadedWorkflow.value).forEach(([targetNodeId, node]: [string, any]) => {
      if (!node || typeof node !== 'object' || !node.inputs) {
        return
      }

      Object.entries(node.inputs).forEach(([inputKey, inputValue]: [string, any]) => {
        if (Array.isArray(inputValue) && inputValue.length === 2) {
          const sourceNodeId = String(inputValue[0])

          edges.push({
            id: `${sourceNodeId}-${targetNodeId}-${inputKey}`,
            source: sourceNodeId,
            target: targetNodeId,
            type: 'smoothstep',
            animated: true,
            style: {
              stroke: 'rgba(0, 255, 255, 0.5)',
              strokeWidth: 2
            }
          })
        }
      })
    })

    return edges
  })

  return { flowNodes, flowEdges }
}
