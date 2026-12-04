export function detectComfyUINodes(nodes: any[]): {
  hasComfyUI: boolean
  instanceIds: string[]
} {
  const instanceIds: string[] = []
  for (const n of nodes) {
    const data = n.data || {}
    const cid = data.params?.comfyui_instance_id
    if (cid && String(cid).trim()) {
      instanceIds.push(String(cid))
    }
    const et = data.engineType || n.engineType
    if (et === 'comfyui' && !instanceIds.length) {
      instanceIds.push('unknown')
    }
  }
  return {
    hasComfyUI: instanceIds.length > 0,
    instanceIds: [...new Set(instanceIds)]
  }
}
