// frontend/src/stores/workflowStore.ts
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { useComputeStore } from './computeStore'
import { globalExecutionProgress, globalExecutingNodeId } from '../utils/constants'
import { get } from '../utils/request'

export const useWorkflowStore = defineStore('workflow', () => {
  const activeWorkflowName = ref<string>('Txt2Img-Core.json') 
  const workflowNodes = ref<any[]>([])
  const workflowEdges = ref<any[]>([])
  const rawComfyJSON = ref<any>(null)
  const selectedNodeId = ref<string | null>(null)
  const customWorkflow = ref<any>(null)
  const comfyNodesSchema = ref<any>(null)

  const fetchNodesSchema = async () => {
    try {
      const result = await get<any>('/api/assets/comfy_nodes_schema')
      comfyNodesSchema.value = result.schema
    } catch (err) {
      console.error("无法拉取底层节点 Schema:", err)
    }
  }

  const pollTaskStatus = (taskId: string) => {
    // 立即清零进度
    globalExecutionProgress.value = 0
    globalExecutingNodeId.value = null

    const interval = setInterval(async () => {
      try {
        const data = await get<any>(`/api/generate/task/${taskId}/status`)
        // 更新进度和当前高亮节点
        if (data.progress) globalExecutionProgress.value = data.progress
        if (data.current_node) globalExecutingNodeId.value = data.current_node

        // 任务结束，停止轮询
        if (data.status === 'completed' || data.status === 'failed') {
          clearInterval(interval)
          setTimeout(() => {
            // 延迟一秒后清除高亮和进度，提升视觉体验
            globalExecutionProgress.value = 0
            globalExecutingNodeId.value = null
          }, 1500)
        }
      } catch (err) {
        console.error("轮询任务状态失败:", err)
      }
    }, 1000) // 每 1 秒轮询一次
  }

  const activeNodes = computed(() => {
    const result = { kSampler: null as any, loras: [] as any[], controlNets: [] as any[], latent: null as any, checkpoints: [] as any[] }
    if (!rawComfyJSON.value || Object.keys(rawComfyJSON.value).length === 0) return result
    
    for (const [id, node] of Object.entries(rawComfyJSON.value)) {
      const n = node as any
      if (!n || !n.class_type) continue
      if (n.class_type.includes('CheckpointLoader')) {
        result.checkpoints.push({ id, node: n })
      }
      else if (n.class_type.includes('KSampler')) result.kSampler = { id, node: n }
      else if (n.class_type.includes('LoraLoader')) result.loras.push({ id, node: n })
      else if (n.class_type.includes('ControlNetApply')) {
        let loaderNode = null
        if (n.inputs && n.inputs.control_net && Array.isArray(n.inputs.control_net)) {
          const loaderId = n.inputs.control_net[0]
          if (rawComfyJSON.value[loaderId]) loaderNode = rawComfyJSON.value[loaderId]
        }
        result.controlNets.push({ id, node: n, loader: loaderNode })
      }
      else if (n.class_type === 'EmptyLatentImage') result.latent = { id, node: n }
    }
    return result
  })

  // 与算力中枢联动计算 VRAM 溢出风险
  const vramEstimate = computed(() => {
    const computeStore = useComputeStore()
    if (!rawComfyJSON.value || Object.keys(rawComfyJSON.value).length === 0) return { usage: 0, percentage: 0, status: 'SAFE', color: 'bg-cyber-blue' }
    let usageGB = 2.5 
    let pixelCount = 512 * 512
    let hasSDXL = false
    for (const node of Object.values(rawComfyJSON.value) as any[]) {
      if (node.class_type.includes('CheckpointLoader') && node.inputs?.ckpt_name?.toLowerCase().includes('xl')) hasSDXL = true
      if (node.class_type.includes('LoraLoader')) usageGB += 0.2 
      if (node.class_type.includes('ControlNetLoader')) usageGB += 1.2 
      if (node.class_type === 'EmptyLatentImage') pixelCount = (node.inputs?.width || 512) * (node.inputs?.height || 512)
    }
    usageGB += hasSDXL ? 6.5 : 2.5 
    if (pixelCount > 1024 * 1024) usageGB += (pixelCount / (1024 * 1024)) * 2.0 
    const percentage = Math.min((usageGB / computeStore.totalVram) * 100, 100)
    let status = 'SAFE'; let color = 'bg-green-500 shadow-[0_0_10px_#22c55e]'
    if (percentage > 90) { status = 'OOM RISK'; color = 'bg-red-500 shadow-[0_0_10px_#ef4444] animate-pulse' }
    else if (percentage > 75) { status = 'HIGH LOAD'; color = 'bg-yellow-400 shadow-[0_0_10px_#facc15]' }
    return { usage: usageGB.toFixed(1), total: computeStore.totalVram.toFixed(1), percentage, status, color }
  })

  const loadTemplate = async (filename: string) => {
    const computeStore = useComputeStore()
    activeWorkflowName.value = filename
    selectedNodeId.value = null
    try {
      const result = await get<any>(`/api/assets/workflow/${filename}`)
      const json = result.data
        for (const key in json) {
          const node = json[key]
          if (node && node.class_type && typeof node.class_type === 'string') {
            if (node.class_type.includes('CheckpointLoader') && node.inputs?.ckpt_name) { if (computeStore.availableCheckpoints.length > 0 && !computeStore.availableCheckpoints.includes(node.inputs.ckpt_name)) node.inputs.ckpt_name = computeStore.availableCheckpoints[0] }
            if (node.class_type.includes('LoraLoader') && node.inputs?.lora_name) { if (computeStore.availableLoras.length > 0 && !computeStore.availableLoras.includes(node.inputs.lora_name)) node.inputs.lora_name = computeStore.availableLoras[0] }
            if (node.class_type.includes('ControlNetLoader') && node.inputs?.control_net_name) { if (computeStore.availableControlNets.length > 0 && !computeStore.availableControlNets.includes(node.inputs.control_net_name)) node.inputs.control_net_name = computeStore.availableControlNets[0] }
            if (node.class_type.includes('UpscaleModelLoader') && node.inputs?.model_name) { if (computeStore.availableUpscaleModels.length > 0 && !computeStore.availableUpscaleModels.includes(node.inputs.model_name)) node.inputs.model_name = computeStore.availableUpscaleModels[0] }
          }
        }
        rawComfyJSON.value = json
    } catch (err: any) { console.error(`无法加载模板: ${filename}`) }
  }

  const addLoraNode = () => {
    const computeStore = useComputeStore()
    if(!rawComfyJSON.value || Object.keys(rawComfyJSON.value).length === 0) return alert("❌ 请先加载基础工作流")
    selectedNodeId.value = null 
    const json = JSON.parse(JSON.stringify(rawComfyJSON.value))
    const kSamplerEntry = Object.entries(json).find(([_, n]: [string, any]) => n && n.class_type && n.class_type.includes('KSampler'))
    if(!kSamplerEntry) return alert("❌ 未找到 KSampler 节点！")
    const kSampler = kSamplerEntry[1] as any
    const providerId = String(kSampler.inputs.model[0])
    const numericKeys = Object.keys(json).map(Number).filter(n => !isNaN(n))
    const newId = String((numericKeys.length > 0 ? Math.max(...numericKeys) : 100) + 1)
    json[newId] = { class_type: "LoraLoader", inputs: { lora_name: computeStore.availableLoras.length > 0 ? computeStore.availableLoras[0] : "", strength_model: 1.0, strength_clip: 1.0, model: [providerId, 0], clip: [providerId, 1] }, _meta: { pos: [0, 0], title: "LoraLoader" } }
    for(const [id, node] of Object.entries(json)) {
      if(id === newId) continue
      const n = node as any
      if(!n || !n.inputs) continue 
      for(const [inputName, val] of Object.entries(n.inputs)) {
         if(Array.isArray(val) && val.length >= 2 && String(val[0]) === providerId) {
             if(String(val[1]) === "0") n.inputs[inputName] = [newId, 0]
             if(String(val[1]) === "1") n.inputs[inputName] = [newId, 1]
         }
      }
    }
    rawComfyJSON.value = json
  }

  const addControlNetNode = () => {
    const computeStore = useComputeStore()
    if(!rawComfyJSON.value || Object.keys(rawComfyJSON.value).length === 0) return alert("❌ 请先加载基础工作流")
    selectedNodeId.value = null 
    const json = JSON.parse(JSON.stringify(rawComfyJSON.value))
    const kSamplerEntry = Object.entries(json).find(([_, n]: [string, any]) => n && n.class_type && n.class_type.includes('KSampler'))
    if(!kSamplerEntry) return alert("❌ 未找到 KSampler 节点！")
    const kSampler = kSamplerEntry[1] as any
    const oldPos = kSampler.inputs.positive; const oldNeg = kSampler.inputs.negative
    const numericKeys = Object.keys(json).map(Number).filter(n => !isNaN(n))
    let maxId = numericKeys.length > 0 ? Math.max(...numericKeys) : 100
    const cnLoaderId = String(++maxId); const imgLoaderId = String(++maxId); const cnApplyId = String(++maxId)
    json[imgLoaderId] = { class_type: "LoadImage", inputs: { image: "upload_your_image.png", upload: "image" }, _meta: { pos: [0, 0], title: "📥 Preprocessed Image" } }
    json[cnLoaderId] = { class_type: "ControlNetLoader", inputs: { control_net_name: computeStore.availableControlNets.length > 0 ? computeStore.availableControlNets[0] : "no_controlnet_found.pth" }, _meta: { pos: [0, 0], title: "🧠 ControlNet Model" } }
    json[cnApplyId] = { class_type: "ControlNetApplyAdvanced", inputs: { positive: oldPos, negative: oldNeg, control_net: [cnLoaderId, 0], image: [imgLoaderId, 0], strength: 1.0, start_percent: 0.0, end_percent: 1.0 }, _meta: { pos: [0, 0], title: "⚙️ Apply ControlNet" } }
    kSampler.inputs.positive = [cnApplyId, 0]; kSampler.inputs.negative = [cnApplyId, 1]
    rawComfyJSON.value = json
  }

  const removeLoraNode = (nodeId: string) => {
    if (!rawComfyJSON.value || !rawComfyJSON.value[nodeId]) return
    selectedNodeId.value = null 
    const json = JSON.parse(JSON.stringify(rawComfyJSON.value))
    const loraNode = json[nodeId]
    const upstreamModel = loraNode.inputs.model; const upstreamClip = loraNode.inputs.clip
    for (const [id, node] of Object.entries(json)) {
      if (id === nodeId) continue
      const n = node as any
      if (!n.inputs) continue
      for (const [inputName, val] of Object.entries(n.inputs)) {
          if (Array.isArray(val) && String(val[0]) === nodeId) {
              if (String(val[1]) === "0") n.inputs[inputName] = upstreamModel 
              if (String(val[1]) === "1") n.inputs[inputName] = upstreamClip  
          }
      }
    }
    delete json[nodeId]
    rawComfyJSON.value = json
  }

  const removeControlNetNode = (nodeId: string) => {
    if (!rawComfyJSON.value || !rawComfyJSON.value[nodeId]) return
    selectedNodeId.value = null 
    const json = JSON.parse(JSON.stringify(rawComfyJSON.value))
    let applyNodeId = nodeId
    const clickedNode = json[nodeId]
    if (clickedNode.class_type.includes('ControlNetLoader')) {
       const found = Object.entries(json).find(([_, n]: [string, any]) => n.class_type.includes('ControlNetApply') && n.inputs?.control_net?.[0] === nodeId)
       if (found) applyNodeId = found[0]
    } else if (clickedNode.class_type === 'LoadImage') {
       const found = Object.entries(json).find(([_, n]: [string, any]) => n.class_type.includes('ControlNetApply') && n.inputs?.image?.[0] === nodeId)
       if (found) applyNodeId = found[0]
    }
    const applyNode = json[applyNodeId]
    if (!applyNode) return 
    const upstreamPos = applyNode.inputs.positive; const upstreamNeg = applyNode.inputs.negative
    for (const [id, node] of Object.entries(json)) {
      if (id === applyNodeId) continue
      const n = node as any
      if (!n.inputs) continue
      for (const [inputName, val] of Object.entries(n.inputs)) {
          if (Array.isArray(val) && String(val[0]) === applyNodeId) {
              if (String(val[1]) === "0") n.inputs[inputName] = upstreamPos 
              if (String(val[1]) === "1") n.inputs[inputName] = upstreamNeg  
          }
      }
    }
    if (Array.isArray(applyNode.inputs.control_net)) delete json[String(applyNode.inputs.control_net[0])]
    if (Array.isArray(applyNode.inputs.image)) delete json[String(applyNode.inputs.image[0])]
    delete json[applyNodeId]
    rawComfyJSON.value = json
  }

  const clearWorkflow = () => {
    workflowNodes.value = []
    workflowEdges.value = []
    rawComfyJSON.value = {}
    selectedNodeId.value = null
    customWorkflow.value = null
    
    window.dispatchEvent(new CustomEvent('sync-workflow-graph', { detail: null }))
  }

  const applyMutations = (mutations: any) => {
  if (!mutations || !rawComfyJSON.value) return false
  let isMutated = false
  const jsonObj = JSON.parse(JSON.stringify(rawComfyJSON.value)) // 深拷贝

  // 1. 删除节点
  if (mutations.remove_nodes && mutations.remove_nodes.length > 0) {
    mutations.remove_nodes.forEach((nodeId: string) => {
      delete jsonObj[nodeId]
    })
    isMutated = true
  }

  // 2. 修改现有节点的参数
  if (mutations.modify_inputs && Object.keys(mutations.modify_inputs).length > 0) {
    for (const [nodeId, inputs] of Object.entries(mutations.modify_inputs)) {
      if (jsonObj[nodeId]) {
        jsonObj[nodeId].inputs = { ...jsonObj[nodeId].inputs, ...(inputs as object) }
      }
    }
    isMutated = true
  }

  // 3. 新增节点
  if (mutations.add_nodes && mutations.add_nodes.length > 0) {
    mutations.add_nodes.forEach((nodeDef: any) => {
      
      // 处理 LLM 自动添加 LoRA 的特殊情况
      if (nodeDef.class_type === 'LoraLoader') {
        // 先调用底层的接线方法，这会修改原始的 rawComfyJSON.value
        addLoraNode() 
        
        // 原始数据变了，必须重新同步到我们当前的深拷贝工作副本(jsonObj)中！
        Object.assign(jsonObj, JSON.parse(JSON.stringify(rawComfyJSON.value)))
        
        // 在最新的工作副本中，找到刚加的 LoRA，把 LLM 建议的参数（模型名、权重）填进去
        const loraNodes = Object.entries(jsonObj).filter(([_, n]: any) => (n as any).class_type === 'LoraLoader')
        if (loraNodes.length > 0) {
          const lastLora = loraNodes[loraNodes.length - 1]
          Object.assign((lastLora[1] as any).inputs, nodeDef.inputs || {})
        }
      } else {
        // 普通孤岛节点的添加逻辑 (保持不变)
        const existingIds = Object.keys(jsonObj).map(n => Number(n)).filter(n => !isNaN(n))
        const newId = String(existingIds.length > 0 ? Math.max(...existingIds) + 1 : 1)
        jsonObj[newId] = { class_type: nodeDef.class_type, inputs: nodeDef.inputs || {} }
      }
    })
    isMutated = true
  }

  // 应用修改并利用之前的全局同步事件通知 UI 重绘
  if (isMutated) {
    rawComfyJSON.value = jsonObj
    window.dispatchEvent(new CustomEvent('sync-workflow-graph', { detail: jsonObj }))
    return true
  }
  return false
}

  return {
    activeWorkflowName, workflowNodes, workflowEdges, rawComfyJSON, selectedNodeId, customWorkflow,
    activeNodes, vramEstimate, loadTemplate, addLoraNode, addControlNetNode, removeLoraNode, removeControlNetNode,
    comfyNodesSchema, fetchNodesSchema, pollTaskStatus, clearWorkflow, applyMutations
  }
})