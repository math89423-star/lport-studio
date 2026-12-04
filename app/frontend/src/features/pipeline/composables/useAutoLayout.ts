import dagre from 'dagre'

/** 节点最大宽度（CSS max-width，布局以最坏情况计算避免遮挡） */
const NODE_WIDTH = 600
/** 节点头部固定高度 */
const HEADER_HEIGHT = 50
/** 每个参数项高度（名称行 + 值行） */
const PARAM_ITEM_HEIGHT = 45
/** 输出端口区域高度 */
const OUTPUT_SECTION_HEIGHT = 50
/** 结果预览区最小高度（展开态 + flex 填充） */
const RESULT_PREVIEW_HEIGHT = 200
/** 节点最大高度（CSS max-height） */
const MAX_HEIGHT = 600

function estimateNodeHeight(node: any): number {
  const data = node.data || {}

  // 参数数量（pinned 或全部 params）
  const pinnedCount = data.pinnedParams?.length
    || (data.params ? Object.keys(data.params).length : 0)

  // 是否有结果预览
  const hasResult = !!data.result && Object.keys(data.result).length > 0

  // 是否有输出端口
  const outputCount = data.outputs?.length || 0
  const hasOutputs = outputCount > 0

  let h = HEADER_HEIGHT
  h += pinnedCount * PARAM_ITEM_HEIGHT
  if (hasOutputs) h += OUTPUT_SECTION_HEIGHT
  if (hasResult) h += RESULT_PREVIEW_HEIGHT

  return Math.min(Math.round(h), MAX_HEIGHT)
}

export function autoLayoutNodes(nodes: any[], edges: any[]): any[] {
  if (nodes.length === 0) return nodes

  const g = new dagre.graphlib.Graph()
  // rankdir LR: ranks 从左到右，同 rank 内节点从上到下排列
  // nodesep: 同 rank 内节点垂直间距（为 max-height 600 节点留足空间）
  // ranksep: 不同 rank 间水平间距（为 max-width 600 节点留足空间）
  g.setGraph({
    rankdir: 'LR',
    nodesep: 120,
    ranksep: 160,
    marginx: 60,
    marginy: 60,
  })
  g.setDefaultEdgeLabel(() => ({}))

  // 预计算每个节点的实际高度
  const nodeHeights = new Map<string, number>()
  for (const node of nodes) {
    const h = estimateNodeHeight(node)
    nodeHeights.set(node.id, h)
    g.setNode(node.id, { width: NODE_WIDTH, height: h })
  }

  for (const edge of edges) {
    g.setEdge(edge.source, edge.target)
  }

  dagre.layout(g)

  return nodes.map((node) => {
    const pos = g.node(node.id)
    const h = nodeHeights.get(node.id) || MAX_HEIGHT
    if (!pos) return node
    return {
      ...node,
      position: {
        x: pos.x - NODE_WIDTH / 2,
        y: pos.y - h / 2,
      },
    }
  })
}
