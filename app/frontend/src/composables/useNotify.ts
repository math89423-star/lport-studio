import { useMessage, useDialog } from 'naive-ui'

/**
 * 统一通知系统 —— 替代原生 alert/confirm。
 * 所有用户反馈走 Naive UI，保证视觉一致。
 */
export function useNotify() {
  const message = useMessage()
  const dialog = useDialog()

  function success(msg: string, options?: { duration?: number }) {
    message.success(msg, { duration: options?.duration ?? 3000 })
  }

  function error(msg: string, options?: { duration?: number }) {
    message.error(msg, { duration: options?.duration ?? 5000 })
  }

  function warning(msg: string, options?: { duration?: number }) {
    message.warning(msg, { duration: options?.duration ?? 4000 })
  }

  function info(msg: string, options?: { duration?: number }) {
    message.info(msg, { duration: options?.duration ?? 3000 })
  }

  /** 确认对话框 —— 替代原生 confirm() */
  function confirm(
    title: string,
    content?: string,
    options?: { positiveText?: string; negativeText?: string }
  ): Promise<boolean> {
    return new Promise((resolve) => {
      dialog.warning({
        title,
        content: content || '',
        positiveText: options?.positiveText || '确认',
        negativeText: options?.negativeText || '取消',
        onPositiveClick: () => resolve(true),
        onNegativeClick: () => resolve(false),
        onClose: () => resolve(false),
      })
    })
  }

  /** 删除确认 —— 红色警告样式 */
  function confirmDelete(itemName?: string): Promise<boolean> {
    return new Promise((resolve) => {
      dialog.error({
        title: '确认删除',
        content: itemName ? `确定要删除「${itemName}」吗？此操作不可恢复。` : '确定要删除吗？此操作不可恢复。',
        positiveText: '删除',
        negativeText: '取消',
        onPositiveClick: () => resolve(true),
        onNegativeClick: () => resolve(false),
        onClose: () => resolve(false),
      })
    })
  }

  return { success, error, warning, info, confirm, confirmDelete }
}
