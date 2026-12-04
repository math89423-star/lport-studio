// features/templates/composables/useTaskTypeFilter.ts
import { ref, computed } from 'vue'
import type { MediaType, TaskTypeOption } from '../types'
import { DEFAULT_TASK_TYPE_OPTIONS } from '../types'
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'

const LS_KEY = 'lport_task_type_options'

function load(): Record<MediaType, TaskTypeOption[]> {
  try {
    const raw = safeLocalStorage.getItem(LS_KEY)
    if (!raw) return structuredClone(DEFAULT_TASK_TYPE_OPTIONS)
    const parsed = JSON.parse(raw) as Record<MediaType, TaskTypeOption[]>
    // 确保每个 mediaType 至少有默认集兜底
    for (const mt of ['image', 'video'] as MediaType[]) {
      if (!parsed[mt] || !Array.isArray(parsed[mt]) || parsed[mt].length === 0) {
        parsed[mt] = structuredClone(DEFAULT_TASK_TYPE_OPTIONS[mt])
      }
    }
    return parsed
  } catch {
    return structuredClone(DEFAULT_TASK_TYPE_OPTIONS)
  }
}

function save(data: Record<MediaType, TaskTypeOption[]>) {
  safeLocalStorage.setItem(LS_KEY, JSON.stringify(data))
}

export function useTaskTypeFilter() {
  const taskTypeOptions = ref<Record<MediaType, TaskTypeOption[]>>(load())

  /** 当前媒体类型对应的任务类型选项 */
  function optionsFor(mediaType: MediaType): TaskTypeOption[] {
    return taskTypeOptions.value[mediaType] || []
  }

  /** 添加自定义任务类型 */
  function addTaskType(mediaType: MediaType, label: string, value?: string) {
    const key = value || label.toLowerCase().replace(/\s+/g, '_').replace(/[^a-z0-9_]/g, '')
    const list = taskTypeOptions.value[mediaType]
    if (!list) return
    // 不允许重复 value
    if (list.some(o => o.value === key)) return false
    list.push({ value: key, label, builtin: false })
    save(taskTypeOptions.value)
    return true
  }

  /** 删除任务类型（仅允许删除非内置项） */
  function removeTaskType(mediaType: MediaType, value: string): boolean {
    const list = taskTypeOptions.value[mediaType]
    if (!list) return false
    const idx = list.findIndex(o => o.value === value)
    if (idx === -1) return false
    if (list[idx].builtin) return false // 内置项不可删除
    list.splice(idx, 1)
    save(taskTypeOptions.value)
    return true
  }

  /** 重命名自定义任务类型（仅改 label，不改 value key） */
  function renameTaskType(mediaType: MediaType, value: string, newLabel: string): boolean {
    const list = taskTypeOptions.value[mediaType]
    if (!list) return false
    const opt = list.find(o => o.value === value)
    if (!opt || opt.builtin) return false // 内置项不可改名
    opt.label = newLabel.trim()
    save(taskTypeOptions.value)
    return true
  }

  /** 恢复默认 */
  function resetToDefaults() {
    taskTypeOptions.value = structuredClone(DEFAULT_TASK_TYPE_OPTIONS)
    save(taskTypeOptions.value)
  }

  return {
    taskTypeOptions,
    optionsFor,
    addTaskType,
    removeTaskType,
    renameTaskType,
    resetToDefaults
  }
}
