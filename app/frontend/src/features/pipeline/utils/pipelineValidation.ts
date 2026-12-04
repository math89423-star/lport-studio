export interface ValidationResult {
  valid: boolean
  error?: string
}

function getNodeRole(n: any): string {
  return (n.data as any)?.role || 'process'
}

export function validatePipeline(nodes: any[], edges: any[]): ValidationResult {
  if (!nodes.length) {
    return { valid: false, error: '管线为空：请先从左侧节点库拖拽节点到画布' }
  }

  const outputNodes = nodes.filter(n => {
    const role = getNodeRole(n)
    return role === 'output' || role === 'side_effect'
  })
  if (!outputNodes.length) {
    return { valid: false, error: '管线必须至少包含一个输出节点（如 text_output / image_output）' }
  }

  const danglingOutputs = outputNodes
    .filter(n => !edges.some(e => e.target === n.id))
    .map(n => n.id)
  if (danglingOutputs.length) {
    return { valid: false, error: `以下输出节点未连线，无法获取上游数据: ${danglingOutputs.join(', ')}` }
  }

  return { valid: true }
}
