import { ref } from 'vue'
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'

export function useFontScale(storageKey: string, defaultScale = 1) {
  const scale = ref(defaultScale)

  function loadScale() {
    try {
      const raw = safeLocalStorage.getItem(storageKey)
      if (!raw) return
      const saved = parseFloat(raw)
      if (!isNaN(saved) && saved > 0) {
        scale.value = Math.min(Math.max(saved, 0.5), 2.0)
      }
    } catch (e) {
      console.warn('加载字体缩放配置失败', e)
    }
  }

  function saveScale() {
    try {
      safeLocalStorage.setItem(storageKey, String(scale.value))
    } catch (e) {
      console.warn('保存字体缩放配置失败', e)
    }
  }

  function setScale(newScale: number) {
    scale.value = Math.min(Math.max(newScale, 0.5), 2)
    saveScale()
  }

  function increaseScale() {
    setScale(scale.value + 0.1)
  }

  function decreaseScale() {
    setScale(scale.value - 0.1)
  }

  function resetScale() {
    setScale(defaultScale)
  }

  return {
    scale,
    loadScale,
    saveScale,
    setScale,
    increaseScale,
    decreaseScale,
    resetScale
  }
}
