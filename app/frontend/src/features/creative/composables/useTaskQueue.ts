// src/features/creative/composables/useTaskQueue.ts
import { ref, onUnmounted } from 'vue'
import axios from 'axios'

export interface Task {
  id: string
  status: 'pending' | 'running' | 'completed' | 'failed'
  template_id?: string
  template_name?: string
  display_name?: string
  created_at: string
  updated_at: string
  started_at?: string | null
  completed_at?: string | null
  progress?: number
  current_node?: string | null
  // image_url 以对齐后端的数据结构
  image_url?: string
  result_image?: string
  error?: string
}

export function useTaskQueue() {
  const tasks = ref<Task[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const activeTaskId = ref<string | null>(null)
  const activeTask = ref<Task | null>(null)
  // 上一次任务列表的轻量指纹，避免数据未变时触发重渲染
  let lastFingerprint = ''
  /** setTimeout 定时器 — 仅在有活跃任务时继续调度，全部终止后自动停 */
  let pollTimer: ReturnType<typeof setTimeout> | null = null
  /** 当前轮询间隔 (ms) */
  const POLL_INTERVAL = 5000

  // 获取任务列表
  async function fetchTasks() {
    // 仅在队列为空时显示 loading 骨架，后续轮询静默更新
    if (tasks.value.length === 0) {
      loading.value = true
    }
    error.value = null

    try {
      // 从 Library 域拉取任务记录
      const response = await axios.get('/api/library/', {
        params: {
          page: 1,
          page_size: 50,
          sort_by: 'date',
          sort_order: 'desc'
        }
      })

      // 兼容后端的响应体结构 (items 或 data)
      const items = response.data.items || response.data.data || []

      // 后端 TaskLog 模型返回的是 `image_url`，
      // 如果前端 UI 组件里写死的是 `result_image`，这里做一次向下兼容的映射
      const mapped: Task[] = items.map((task: any) => ({
        ...task,
        result_image: task.image_url || task.result_image
      }))

      // 对 pending/running 的任务逐个抓实时进度（library 接口不返回 progress/started_at）
      const activeTasks = mapped.filter(t => t.status === 'pending' || t.status === 'running')
      if (activeTasks.length > 0) {
        const statusList = await Promise.all(activeTasks.map(async t => {
          try {
            const res = await axios.get(`/api/generate/status/${t.id}`)
            return { id: t.id, data: res.data }
          } catch {
            return null
          }
        }))
        const byId = new Map<string, any>()
        statusList.forEach(s => { if (s) byId.set(s.id, s.data) })
        mapped.forEach(t => {
          const s = byId.get(t.id)
          if (!s) return
          // 后端返回形如 { status, progress, current_node, image_url, ... } 或外层 data 包一层
          const payload = s.data ?? s
          if (payload.status) t.status = payload.status
          if (typeof payload.progress === 'number') t.progress = payload.progress
          if (payload.current_node !== undefined) t.current_node = payload.current_node
          if (payload.started_at) t.started_at = payload.started_at
        })
      }

      // 轻量指纹: 仅在数据实质变化时执行就地更新，避免全量数组替换触发 v-for 重渲染
      // 先按 id 排序以保证跨轮询的指纹稳定 (API 返回顺序可能波动)
      const sorted = [...mapped].sort((a, b) => (a.id < b.id ? -1 : 1))
      const fp = sorted.map(t => `${t.id}:${t.status}:${t.progress ?? ''}:${t.updated_at}`).join('|')
      if (fp !== lastFingerprint) {
        lastFingerprint = fp
        patchTasksInPlace(sorted)

        // 若当前选中的任务仍在列表里，同步刷新其引用
        if (activeTaskId.value) {
          const found = (tasks.value as Task[]).find(t => t.id === activeTaskId.value)
          if (found && found !== activeTask.value) activeTask.value = found
        }
      }

      // 返回是否还有活跃任务 — 调用方据此决定是否继续轮询
      return activeTasks.length > 0
    } catch (err: any) {
      error.value = err.response?.data?.error || err.message || 'Unknown error'
      console.error('❌ 任务列表获取失败:', err)
      return false
    } finally {
      loading.value = false
    }
  }

  /** 调度下一轮轮询 — 仅在有活跃任务时继续，全部终止后自动停 */
  function schedulePoll() {
    stopPolling()
    pollTimer = setTimeout(async () => {
      const hasActive = await fetchTasks()
      if (hasActive) {
        schedulePoll() // 仍有 pending/running → 继续
      }
      // else: 全部终止 → 自动停，不再浪费请求
    }, POLL_INTERVAL)
  }

  /** 就地更新 tasks 数组 — 不替换引用，Vue 按 key 精确 patch 各 card */
  function patchTasksInPlace(mapped: Task[]) {
    const cur = tasks.value as Task[]
    const curById = new Map(cur.map(t => [t.id, t]))
    const newIds = new Set(mapped.map(t => t.id))

    // 1) 更新已存在项 + 追加新项
    mapped.forEach(newTask => {
      const existing = curById.get(newTask.id)
      if (existing) {
        // 仅赋值变化字段，避免无差异写入
        if (existing.status !== newTask.status) existing.status = newTask.status
        if (existing.progress !== newTask.progress) existing.progress = newTask.progress
        if (existing.current_node !== newTask.current_node) existing.current_node = newTask.current_node
        if (existing.started_at !== newTask.started_at) existing.started_at = newTask.started_at
        if (existing.updated_at !== newTask.updated_at) existing.updated_at = newTask.updated_at
        if (existing.completed_at !== newTask.completed_at) existing.completed_at = newTask.completed_at
        if (existing.result_image !== newTask.result_image) existing.result_image = newTask.result_image
        if (existing.image_url !== newTask.image_url) existing.image_url = newTask.image_url
        if (existing.error !== newTask.error) existing.error = newTask.error
        if (existing.display_name !== newTask.display_name) existing.display_name = newTask.display_name
        if (existing.template_name !== newTask.template_name) existing.template_name = newTask.template_name
        if (existing.template_id !== newTask.template_id) existing.template_id = newTask.template_id
      } else {
        cur.push(newTask)
      }
    })

    // 2) 移除已不存在的任务 (倒序遍历避免索引偏移)
    for (let i = cur.length - 1; i >= 0; i--) {
      if (!newIds.has(cur[i].id)) {
        cur.splice(i, 1)
      }
    }
  }

  // 开始轮询 — 首载拉取后，仅在有活跃任务时持续
  function startPolling() {
    stopPolling()
    // 立即首拉，如果返回有活跃任务则开始调度
    fetchTasks().then(hasActive => {
      if (hasActive) schedulePoll()
    })
  }

  // 停止轮询
  function stopPolling() {
    if (pollTimer) {
      clearTimeout(pollTimer)
      pollTimer = null
    }
  }

  /** 用户操作后刷新队列 (生成/取消/删除) — 拉取并视活跃状态决定是否恢复轮询 */
  async function refreshAfterAction() {
    stopPolling()
    const hasActive = await fetchTasks()
    if (hasActive) schedulePoll()
  }

  // 取消（中断）任务
  async function cancelTask(taskId: string) {
    try {
      await axios.post(`/api/generate/stop/${taskId}`)
      await refreshAfterAction()
    } catch (err: any) {
      console.error('❌ 取消任务失败:', err)
      throw err
    }
  }

  // 删除任务记录
  async function deleteTask(taskId: string) {
    try {
      await axios.delete(`/api/library/${taskId}`)
      await refreshAfterAction()
    } catch (err: any) {
      console.error('❌ 删除任务失败:', err)
      throw err
    }
  }

  // 设置当前激活的任务
  function setActiveTask(taskId: string | null) {
    activeTaskId.value = taskId
    if (taskId) {
      activeTask.value = tasks.value.find(t => t.id === taskId) || null
    } else {
      activeTask.value = null
    }
  }

  // 组件卸载时停止轮询
  onUnmounted(() => {
    stopPolling()
  })

  return {
    tasks,
    loading,
    error,
    activeTaskId,
    activeTask,
    setActiveTask,
    fetchTasks,
    refreshAfterAction,
    startPolling,
    stopPolling,
    cancelTask,
    deleteTask
  }
}