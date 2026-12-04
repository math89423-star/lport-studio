import { ref, onBeforeUnmount } from 'vue'

type ResizeSide = 'left' | 'right' | null

interface ResizeConstraints {
  minLeft: number
  maxLeft: number
  minRight: number
  maxRight: number
  minCenter: number
}

export function useResizablePanel(
  leftWidth: { value: number },
  rightWidth: { value: number },
  constraints: ResizeConstraints,
  onResizeEnd?: () => void
) {
  const resizing = ref<ResizeSide>(null)

  function startResize(side: 'left' | 'right', e: MouseEvent) {
    e.preventDefault()
    resizing.value = side
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
  }

  function onMouseMove(e: MouseEvent) {
    if (!resizing.value) return
    const totalW = window.innerWidth
    if (resizing.value === 'left') {
      const next = e.clientX
      const maxAllowed = Math.min(constraints.maxLeft, totalW - rightWidth.value - constraints.minCenter)
      leftWidth.value = Math.min(Math.max(next, constraints.minLeft), Math.max(constraints.minLeft, maxAllowed))
    } else if (resizing.value === 'right') {
      const next = totalW - e.clientX
      const maxAllowed = Math.min(constraints.maxRight, totalW - leftWidth.value - constraints.minCenter)
      rightWidth.value = Math.min(Math.max(next, constraints.minRight), Math.max(constraints.minRight, maxAllowed))
    }
  }

  function stopResize() {
    if (!resizing.value) return
    resizing.value = null
    document.body.style.cursor = ''
    document.body.style.userSelect = ''
    if (onResizeEnd) {
      onResizeEnd()
    }
  }

  // 立即绑定 (不在 onMounted 中) — 确保无组件 mount 的测试环境也能触发
  window.addEventListener('mousemove', onMouseMove)
  window.addEventListener('mouseup', stopResize)

  onBeforeUnmount(() => {
    window.removeEventListener('mousemove', onMouseMove)
    window.removeEventListener('mouseup', stopResize)
  })

  return {
    resizing,
    startResize
  }
}
