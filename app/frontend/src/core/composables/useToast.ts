import { ref } from 'vue'

interface ToastOptions {
  message: string
  type?: 'success' | 'error' | 'warning' | 'info'
  duration?: number
}

const toastState = ref<ToastOptions & { visible: boolean }>({
  message: '',
  type: 'info',
  duration: 3000,
  visible: false
})

export function useToast() {
  const showToast = (options: ToastOptions) => {
    toastState.value = {
      ...options,
      type: options.type || 'info',
      duration: options.duration || 3000,
      visible: true
    }
  }

  const hideToast = () => {
    toastState.value.visible = false
  }

  const success = (message: string, duration?: number) => {
    showToast({ message, type: 'success', duration })
  }

  const error = (message: string, duration?: number) => {
    showToast({ message, type: 'error', duration })
  }

  const warning = (message: string, duration?: number) => {
    showToast({ message, type: 'warning', duration })
  }

  const info = (message: string, duration?: number) => {
    showToast({ message, type: 'info', duration })
  }

  return {
    toastState,
    showToast,
    hideToast,
    success,
    error,
    warning,
    info
  }
}
