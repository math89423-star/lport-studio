import { ref } from 'vue'
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'

interface LayoutConfig {
  leftWidth: number
  rightWidth: number
}

interface LayoutConstraints {
  minLeft: number
  maxLeft: number
  minRight: number
  maxRight: number
  minCenter: number
}

export function useThreeColumnLayout(
  storageKey: string,
  defaults: LayoutConfig,
  constraints: LayoutConstraints
) {
  const leftWidth = ref(defaults.leftWidth)
  const rightWidth = ref(defaults.rightWidth)

  function loadLayout() {
    try {
      const raw = safeLocalStorage.getItem(storageKey)
      if (!raw) return
      const saved = JSON.parse(raw)
      if (typeof saved.leftWidth === 'number') {
        leftWidth.value = Math.min(Math.max(saved.leftWidth, constraints.minLeft), constraints.maxLeft)
      }
      if (typeof saved.rightWidth === 'number') {
        rightWidth.value = Math.min(Math.max(saved.rightWidth, constraints.minRight), constraints.maxRight)
      }
    } catch (e) {
      console.warn('加载布局配置失败', e)
    }
  }

  function saveLayout() {
    try {
      safeLocalStorage.setItem(storageKey, JSON.stringify({
        leftWidth: leftWidth.value,
        rightWidth: rightWidth.value
      }))
    } catch (e) {
      console.warn('保存布局配置失败', e)
    }
  }

  return {
    leftWidth,
    rightWidth,
    loadLayout,
    saveLayout
  }
}
