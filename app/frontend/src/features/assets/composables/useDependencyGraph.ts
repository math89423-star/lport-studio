// features/assets/composables/useDependencyGraph.ts
import { ref } from 'vue'
import type { DependencyGraph, DependencyNode, DependencyEdge } from '../types'

export function useDependencyGraph() {
  const graph = ref<DependencyGraph>({ nodes: [], edges: [] })
  const loading = ref(false)
  const error = ref<string | null>(null)
  const selectedNode = ref<string | null>(null)

  // 获取资产的依赖关系图
  const fetchDependencyGraph = async (assetId: string) => {
    loading.value = true
    error.value = null

    try {
      // 开发模式：使用 mock 数据
      if (import.meta.env.DEV) {
        const { fetchMockDependencyGraph } = await import('../mockData')
        const data = await fetchMockDependencyGraph(assetId)
        graph.value = data
        return
      }

      // 生产模式：调用真实 API
      const response = await fetch(`/api/assets/${assetId}/dependencies/`, {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' }
      })

      if (!response.ok) throw new Error('Failed to fetch dependency graph')

      const data = await response.json()
      graph.value = data
    } catch (err) {
      error.value = err instanceof Error ? err.message : 'Unknown error'
      console.error('Failed to fetch dependency graph:', err)
    } finally {
      loading.value = false
    }
  }

  // 获取模板的依赖关系图
  const fetchTemplateDependencies = async (templateId: string) => {
    loading.value = true
    error.value = null

    try {
      if (import.meta.env.DEV) {
        const { fetchMockTemplateDependencies } = await import('../mockData')
        const data = await fetchMockTemplateDependencies(templateId)
        graph.value = data
        return
      }

      const response = await fetch(`/api/templates/${templateId}/dependencies/`, {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' }
      })

      if (!response.ok) throw new Error('Failed to fetch template dependencies')

      const data = await response.json()
      graph.value = data
    } catch (err) {
      error.value = err instanceof Error ? err.message : 'Unknown error'
      console.error('Failed to fetch template dependencies:', err)
    } finally {
      loading.value = false
    }
  }

  // 选择节点
  const selectNode = (nodeId: string | null) => {
    selectedNode.value = nodeId
  }

  // 清空图
  const clearGraph = () => {
    graph.value = { nodes: [], edges: [] }
    selectedNode.value = null
  }

  return {
    graph,
    loading,
    error,
    selectedNode,
    fetchDependencyGraph,
    fetchTemplateDependencies,
    selectNode,
    clearGraph
  }
}
