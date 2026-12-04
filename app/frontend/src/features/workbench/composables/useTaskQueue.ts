// frontend/src/features/creative/composables/useTaskQueue.ts
import { ref, computed, onUnmounted } from 'vue'
import axios from 'axios'

export interface Task {
  id: string
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'
  template_id?: string
  template_name?: string
  created_at: string
  updated_at: string
  progress?: number
  image_url?: string
  result_image?: string
  error?: string
  // 与 workbench/types.ts Task 兼容的字段
  probe_id?: string
  result?: TaskResult
  error_message?: string
  started_at?: number
  completed_at?: number
}

export interface TaskResult {
  image_url: string
  duration: number
  metadata?: Record<string, any>
}

// 🚨 全局单例状态：确保侧边栏和主画板共享同一个焦点
const tasks = ref<Task[]>([])
const activeTaskId = ref<string | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
let pollInterval: number | null = null

export function useTaskQueue() {
  
  // 🚨 动态计算当前选中的任务
  const activeTask = computed(() => tasks.value.find(t => t.id === activeTaskId.value))

  function setActiveTask(id: string | null) {
    activeTaskId.value = id
  }

  async function fetchTasks() {
    loading.value = true
    error.value = null
    try {
      const response = await axios.get('/api/library/', {
        params: { page: 1, page_size: 50, sort_by: 'date', sort_order: 'desc' }
      })
      const items = response.data.items || response.data.data || []
      
      tasks.value = items.map((task: any) => ({
        ...task,
        result_image: task.image_url || task.result_image 
      }))
    } catch (err: any) {
      error.value = err.response?.data?.error || err.message || 'Unknown error'
    } finally {
      loading.value = false
    }
  }

  function startPolling(interval: number = 3000) {
    if (pollInterval) return
    fetchTasks() 
    pollInterval = window.setInterval(() => { fetchTasks() }, interval)
  }

  function stopPolling() {
    if (pollInterval) {
      clearInterval(pollInterval)
      pollInterval = null
    }
  }

  async function cancelTask(taskId: string) {
    try {
      await axios.post(`/api/generate/stop/${taskId}`)
      await fetchTasks() 
    } catch (err: any) { console.error('❌ 取消任务失败:', err) }
  }

  async function deleteTask(taskId: string) {
    try {
      await axios.delete(`/api/library/${taskId}`)
      if (activeTaskId.value === taskId) activeTaskId.value = null // 如果删除的是焦点任务，则清空焦点
      await fetchTasks()
    } catch (err: any) { console.error('❌ 删除任务失败:', err) }
  }

  // 统计信息
  const stats = computed(() => ({
    total: tasks.value.length,
    pending: tasks.value.filter(t => t.status === 'pending').length,
    running: tasks.value.filter(t => t.status === 'running').length,
    completed: tasks.value.filter(t => t.status === 'completed').length,
    failed: tasks.value.filter(t => t.status === 'failed').length
  }))

  // 清空已完成任务
  async function clearCompleted() {
    const completedTasks = tasks.value.filter(t => t.status === 'completed')
    for (const task of completedTasks) {
      await deleteTask(task.id)
    }
  }

  // 重试失败/取消的任务 — 获取原始参数后重新提交
  async function retryTask(taskId: string) {
    try {
      // 1. 获取任务原始参数
      const { data: detail } = await axios.get('/api/library/' + taskId)
      const task = detail.data || detail
      const params = task.params || {}
      // 2. 重新提交生成任务
      await axios.post('/api/generate/submit', {
        ...params,
        template_id: params.template_id || task.template_id,
        task_type: params.task_type || task.task_type || 'txt2img',
      })
      await fetchTasks()
    } catch (err: any) {
      console.error('重试任务失败:', err)
      throw err
    }
  }

  // 添加任务到队列
  function addTasks(newTasks: Task[]) {
    tasks.value.unshift(...newTasks)
  }

  return {
    tasks, activeTaskId, activeTask, setActiveTask, // 🚨 确保这四个焦点控制变量被暴露
    loading, error, fetchTasks, startPolling, stopPolling, cancelTask, deleteTask,
    stats, clearCompleted, retryTask, addTasks
  }
}