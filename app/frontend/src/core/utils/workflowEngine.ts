// frontend/src/utils/workflowEngine.ts
import { MarkerType } from '@vue-flow/core'

// 1. JSON 逆向解析引擎
export function parseComfyJSON(json: any) {
  const parsedNodes: any[] = []
  const parsedEdges: any[] = []
  if (!json) return { nodes: [], edges: [] }

  Object.entries(json).forEach(([id, nodeData]: [string, any]) => {
    parsedNodes.push({
      id: String(id),
      type: 'custom',
      position: { x: 0, y: 0 },
      data: { label: nodeData._meta?.title || nodeData.class_type, comfyNode: nodeData }
    })
    if (nodeData.inputs) {
      Object.entries(nodeData.inputs).forEach(([key, val]) => {
        if (Array.isArray(val) && val.length >= 2 && !isNaN(Number(val[0]))) {
          parsedEdges.push({
            id: `e${val[0]}-${id}-${key}`,
            source: String(val[0]),
            target: String(id),
            sourceHandle: String(val[1]), 
            targetHandle: key,
            animated: true,
            style: { stroke: '#00f0ff', strokeWidth: 2 },
            markerEnd: MarkerType.ArrowClosed
          })
        }
      })
    }
  })
  return { nodes: parsedNodes, edges: parsedEdges }
}

// 2. DAG 自动排版算法
export function applyAutoLayout(nodes: any[], edges: any[]) {
  if (!nodes.length) return
  const levels: Record<string, number> = {}
  nodes.forEach((n: any) => levels[n.id] = 0)
  
  let changed = true
  let maxIterations = 100 
  while (changed && maxIterations > 0) {
    changed = false
    edges.forEach((e: any) => {
      if (levels[e.target] <= levels[e.source]) {
        levels[e.target] = levels[e.source] + 1
        changed = true
      }
    })
    maxIterations--
  }

  const nodesByLevel: Record<number, any[]> = {}
  nodes.forEach((n: any) => {
    const lvl = levels[n.id] || 0
    if (!nodesByLevel[lvl]) nodesByLevel[lvl] = []
    nodesByLevel[lvl].push(n)
  })

  const X_SPACING = 380 
  const Y_SPACING = 240 

  Object.entries(nodesByLevel).forEach(([levelStr, nodesInLevel]) => {
    const lvl = parseInt(levelStr)
    const count = nodesInLevel.length
    const totalHeight = (count - 1) * Y_SPACING
    const startY = 400 - (totalHeight / 2)
    nodesInLevel.forEach((node: any, index: number) => {
      node.position = { x: lvl * X_SPACING + 50, y: startY + index * Y_SPACING }
    })
  })
}

// 3. 连线转 JSON 编译引擎
export function compileToComfyJSON(nodes: any[], edges: any[]) {
  const compiledJSON: Record<string, any> = {}
  nodes.forEach((node: any) => {
    const comfyNode = JSON.parse(JSON.stringify(node.data.comfyNode))
    for (const key in comfyNode.inputs) {
      if (Array.isArray(comfyNode.inputs[key]) && typeof comfyNode.inputs[key][0] === 'string' && !isNaN(Number(comfyNode.inputs[key][0]))) {
        delete comfyNode.inputs[key]
      }
    }
    compiledJSON[node.id] = comfyNode
    compiledJSON[node.id]._meta = { title: node.data.label }
  })
  
  edges.forEach((edge: any) => {
    const targetNode = compiledJSON[edge.target]
    if (targetNode) {
      const inputName = edge.targetHandle || 'input'
      const outputIndex = edge.sourceHandle && !isNaN(Number(edge.sourceHandle)) ? Number(edge.sourceHandle) : 0
      targetNode.inputs[inputName] = [String(edge.source), outputIndex] 
    }
  })
  return compiledJSON
}