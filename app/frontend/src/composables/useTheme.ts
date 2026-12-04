import { useThemeStore } from '@/stores/themeStore'

export type ThemeMode = 'light' | 'dark' | 'auto'

/**
 * Theme composable — thin wrapper around useThemeStore.
 *
 * 保留旧 API 签名以兼容现有调用方。
 * 'auto' 模式目前退化为跟随系统偏好 (与之前行为一致)。
 */
export function useTheme() {
  const store = useThemeStore()

  function initTheme() {
    store.init()
  }

  function setThemeMode(mode: ThemeMode) {
    if (mode === 'auto') {
      const prefersDark = window.matchMedia?.('(prefers-color-scheme: dark)').matches
      store.setTheme(prefersDark ? 'dark' : 'light')
    } else {
      store.setTheme(mode)
    }
  }

  function toggleTheme() {
    store.toggleTheme()
  }

  return {
    themeMode: store.theme,
    appliedTheme: store.theme,
    setThemeMode,
    toggleTheme,
    initTheme,
  }
}
