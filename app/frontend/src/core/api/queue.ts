// src/core/api/queue.ts
// 运行队列：直接读 /api/tasks 的任务状态，取消/删除/重试走执行侧既有入口。

import { del, get, post } from '@/utils/request'

export type QueueTaskStatus = 'pending' | 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'

export interface QueueTask {
  id: string
  task_type?: string | null
  engine_type?: string | null
  status: QueueTaskStatus
  original_prompt?: string | null
  image_url?: string | null
  thumbnail_url?: string | null
  gpu_id?: number | string | null
  error_message?: string | null
  execution_time_ms?: number | null
  created_at?: string | null
  started_at?: string | null
  completed_at?: string | null
}

interface TaskListEnvelope {
  success?: boolean
  data?: QueueTask[]
  total?: number
  error?: string
}

interface LibraryDetail {
  id: string
  params?: Record<string, unknown>
  task_type?: string | null
  template_id?: string | null
}

export async function fetchQueueTasks(status: QueueTaskStatus, limit = 100): Promise<QueueTask[]> {
  const params = new URLSearchParams({ status, limit: String(limit) })
  const response = await get<TaskListEnvelope>(`/api/tasks/?${params.toString()}`)
  return response.data ?? []
}

export async function cancelQueueTask(taskId: string): Promise<void> {
  await post(`/api/generate/stop/${encodeURIComponent(taskId)}`)
}

export async function deleteQueueTask(taskId: string): Promise<void> {
  await del(`/api/library/${encodeURIComponent(taskId)}`)
}

export async function retryQueueTask(taskId: string): Promise<void> {
  const detail = await get<LibraryDetail>(`/api/library/${encodeURIComponent(taskId)}`)
  const params = detail.params ?? {}
  const templateId = typeof params.template_id === 'string' ? params.template_id : detail.template_id
  const taskType = typeof params.task_type === 'string' ? params.task_type : detail.task_type

  await post('/api/generate/submit', {
    ...params,
    ...(templateId ? { template_id: templateId } : {}),
    ...(taskType ? { task_type: taskType } : {}),
  })
}
