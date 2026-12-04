// features/templates/composables/useWorkflowLibrary.ts

import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import type { PipelineWorkflowTemplate } from '../types'
import { PIPELINE_WF_PREFIX, PIPELINE_LOAD_TARGET_KEY } from '../types'
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'

/** 生成简单 uuid */
function generateId(): string {
  return 'pwf_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 8)
}

export function useWorkflowLibrary() {
  const router = useRouter()
  const workflows = ref<PipelineWorkflowTemplate[]>([])
  const loading = ref(false)
  const searchQuery = ref('')

  /** 从 localStorage 加载全部 workflow */
  function fetchWorkflows() {
    loading.value = true
    try {
      const result: PipelineWorkflowTemplate[] = []
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i)
        if (key && key.startsWith(PIPELINE_WF_PREFIX) && key !== PIPELINE_LOAD_TARGET_KEY) {
          try {
            const raw = safeLocalStorage.getItem(key)
            if (raw) {
              const wf = JSON.parse(raw) as PipelineWorkflowTemplate
              result.push(wf)
            }
          } catch {
            // 跳过损坏数据
          }
        }
      }
      // 按更新时间倒序
      result.sort((a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime())
      workflows.value = result
    } finally {
      loading.value = false
    }
  }

  /** 过滤后的 workflow 列表 */
  const filteredWorkflows = computed(() => {
    if (!searchQuery.value.trim()) return workflows.value
    const q = searchQuery.value.toLowerCase()
    return workflows.value.filter(wf =>
      wf.name.toLowerCase().includes(q) ||
      wf.description.toLowerCase().includes(q) ||
      wf.tags.some(t => t.toLowerCase().includes(q))
    )
  })

  /** 保存 workflow 模板 */
  function saveWorkflow(
    name: string,
    description: string,
    nodes: any[],
    edges: any[],
    tags: string[] = []
  ): PipelineWorkflowTemplate {
    const now = new Date().toISOString()
    const template: PipelineWorkflowTemplate = {
      id: generateId(),
      name,
      description,
      nodes,
      edges,
      tags,
      nodeCount: nodes.length,
      createdAt: now,
      updatedAt: now
    }
    const key = PIPELINE_WF_PREFIX + template.id
    safeLocalStorage.setItem(key, JSON.stringify(template))
    // 更新内存列表
    workflows.value.unshift(template)
    return template
  }

  /** 更新 workflow 模板。返回 true 表示保存成功, false 表示 localStorage 写入失败 */
  function updateWorkflow(id: string, updates: Partial<Pick<PipelineWorkflowTemplate, 'name' | 'description' | 'nodes' | 'edges' | 'tags' | 'thumbnail' | 'isFavorited'>>): boolean {
    const key = PIPELINE_WF_PREFIX + id
    const raw = safeLocalStorage.getItem(key)
    if (!raw) return false
    const wf = JSON.parse(raw) as PipelineWorkflowTemplate
    Object.assign(wf, updates, {
      nodeCount: (updates.nodes || wf.nodes).length,
      updatedAt: new Date().toISOString()
    })
    const ok = safeLocalStorage.setItem(key, JSON.stringify(wf))
    if (!ok) return false
    // 更新内存
    const idx = workflows.value.findIndex(w => w.id === id)
    if (idx !== -1) workflows.value[idx] = wf
    return true
  }

  /** 删除 workflow 模板 */
  function deleteWorkflow(id: string) {
    const key = PIPELINE_WF_PREFIX + id
    safeLocalStorage.removeItem(key)
    workflows.value = workflows.value.filter(w => w.id !== id)
  }

  /** 加载 workflow 到管线编辑器 */
  function loadIntoPipeline(id: string) {
    const key = PIPELINE_WF_PREFIX + id
    const raw = safeLocalStorage.getItem(key)
    if (!raw) return
    const wf = JSON.parse(raw) as PipelineWorkflowTemplate
    // 写入桥接 key，PipelineView 在 onMounted 时检测
    safeLocalStorage.setItem(PIPELINE_LOAD_TARGET_KEY, JSON.stringify({
      nodes: wf.nodes,
      edges: wf.edges
    }))
    router.push('/pipeline')
  }

  /** 获取单个 workflow */
  function getWorkflow(id: string): PipelineWorkflowTemplate | null {
    const key = PIPELINE_WF_PREFIX + id
    const raw = safeLocalStorage.getItem(key)
    if (!raw) return null
    try {
      return JSON.parse(raw) as PipelineWorkflowTemplate
    } catch {
      return null
    }
  }

  return {
    workflows,
    loading,
    searchQuery,
    filteredWorkflows,
    fetchWorkflows,
    saveWorkflow,
    updateWorkflow,
    getWorkflow,
    deleteWorkflow,
    loadIntoPipeline
  }
}
