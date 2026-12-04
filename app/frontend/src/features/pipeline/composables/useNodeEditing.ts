/**
 * 节点参数编辑逻辑
 * 负责：参数可编辑性判断、编辑状态管理、编辑交互
 */

import { ref, nextTick } from 'vue'
import { resolveWidget } from '../utils/paramWidgetResolver'

interface Port {
  name: string
  type: string
  portType?: string
  description?: string
  enum?: any[]
  format?: string
  pinnable?: boolean
  importance?: number
  defaultPinned?: boolean
  group?: string
  displayOrder?: number
  minimum?: number
  maximum?: number
}

interface UseNodeEditingOptions {
  connectedInputs: () => Record<string, any>
  findInputByName: (name: string) => Port | undefined
  getEffectiveValue: (paramName: string) => any
  onUpdateParam: (paramName: string, value: any) => void
  onHighlightParam: (paramName: string | null) => void
}

export function useNodeEditing(options: UseNodeEditingOptions) {
  const {
    connectedInputs,
    findInputByName,
    getEffectiveValue,
    onUpdateParam,
    onHighlightParam
  } = options

  // 编辑状态
  const editingParam = ref<string | null>(null)
  const editingValue = ref<any>(null)

  // 判断参数是否可编辑（基础数据类型 + 未连线）
  function isParamEditable(paramName: string): boolean {
    if (connectedInputs()[paramName] !== undefined) return false
    const port = findInputByName(paramName)
    if (!port) return false

    // 支持的可编辑类型
    const editableTypes = ['string', 'number', 'integer', 'boolean', 'any', 'instance']
    const hasEnum = Array.isArray(port.enum) && port.enum.length > 0

    console.log('[useNodeEditing] isParamEditable:', paramName, 'type:', port.type, 'hasEnum:', hasEnum, 'result:', editableTypes.includes(port.type) || hasEnum)

    return editableTypes.includes(port.type) || hasEnum
  }

  // 开始编辑参数
  function startEditParam(paramName: string, ev: MouseEvent) {
    console.log('[useNodeEditing] startEditParam called:', paramName)
    if (!isParamEditable(paramName)) {
      console.log('[useNodeEditing] param not editable, returning')
      return
    }
    ev.stopPropagation()

    editingParam.value = paramName
    // 获取原始值（可能是 undefined/null/空字符串）
    const rawValue = getEffectiveValue(paramName)
    // 对于空值，根据类型设置默认值
    const port = findInputByName(paramName)
    if (rawValue === undefined || rawValue === null || rawValue === '') {
      if (port?.type === 'number' || port?.type === 'integer') {
        editingValue.value = 0
      } else if (port?.type === 'boolean') {
        editingValue.value = false
      } else {
        editingValue.value = ''
      }
    } else {
      editingValue.value = rawValue
    }

    console.log('[useNodeEditing] editing started, value:', editingValue.value)

    // 发送高亮事件到属性面板
    onHighlightParam(paramName)

    // 自动聚焦输入框（延迟到下一帧，确保 DOM 已更新）
    nextTick(() => {
      // 查找当前正在编辑的输入框
      const inputElement = document.querySelector('.param-value.editing input, .param-value.editing select') as HTMLInputElement | HTMLSelectElement
      if (inputElement) {
        inputElement.focus()
        if (inputElement instanceof HTMLInputElement && inputElement.type !== 'number') {
          inputElement.select()
        }
      }
    })
  }

  // 完成编辑参数
  function finishEditParam() {
    if (!editingParam.value) return

    const paramName = editingParam.value
    const newValue = editingValue.value
    const oldValue = getEffectiveValue(paramName)

    if (newValue !== oldValue) {
      onUpdateParam(paramName, newValue)
    }

    editingParam.value = null
    editingValue.value = null
    onHighlightParam(null)
  }

  // 取消编辑参数
  function cancelEditParam() {
    editingParam.value = null
    editingValue.value = null
    onHighlightParam(null)
  }

  // 参数编辑键盘事件
  function onParamEditKeydown(ev: KeyboardEvent) {
    if (ev.key === 'Enter') {
      ev.preventDefault()
      finishEditParam()
    } else if (ev.key === 'Escape') {
      ev.preventDefault()
      cancelEditParam()
    }
  }

  // 获取参数的 widget 类型
  function getParamWidgetType(paramName: string): string {
    const port = findInputByName(paramName)
    if (!port) return 'text'
    return resolveWidget({ name: paramName, type: port.type, enum: port.enum })
  }

  return {
    // 状态
    editingParam,
    editingValue,

    // 方法
    isParamEditable,
    startEditParam,
    finishEditParam,
    cancelEditParam,
    onParamEditKeydown,
    getParamWidgetType
  }
}
