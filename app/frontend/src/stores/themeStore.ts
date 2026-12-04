import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { useStorage } from '@vueuse/core'
import type { GlobalThemeOverrides } from 'naive-ui'
import { buildNaiveTheme } from '@/config/naive-theme-factory'

export type ThemeMode = 'dark' | 'light'

const STORAGE_KEY = 'app_theme'
const LEGACY_KEYS = ['lport_theme_mode', 'app-theme']

function migrateLegacyKeys(): ThemeMode | null {
  for (const key of LEGACY_KEYS) {
    try {
      const raw = localStorage.getItem(key)
      if (!raw) continue
      // 读取后立即清除旧 key
      localStorage.removeItem(key)
      // useTheme.ts 旧格式: 'dark' | 'light' | 'auto'; 'auto' → 系统偏好
      if (raw === 'dark' || raw === 'cyberpunk') return 'dark'
      if (raw === 'light' || raw === 'minimal') return 'light'
      if (raw === 'auto') {
        const prefersDark = window.matchMedia?.('(prefers-color-scheme: dark)').matches
        return prefersDark ? 'dark' : 'light'
      }
    } catch {
      // ignore inaccessible keys
    }
  }
  return null
}

export const useThemeStore = defineStore('theme', () => {
  // 1. 迁移旧 key → 新 key
  const migrated = migrateLegacyKeys()

  // 2. 主状态 — 唯一信源
  const theme = useStorage<ThemeMode>(STORAGE_KEY, migrated ?? 'dark')

  // 3. DOM 同步
  function syncToDOM() {
    document.documentElement.setAttribute('data-theme', theme.value)
    document.documentElement.style.colorScheme = theme.value
  }

  // 4. 切换主题
  function setTheme(t: ThemeMode) {
    theme.value = t
    syncToDOM()
  }

  function toggleTheme() {
    setTheme(theme.value === 'dark' ? 'light' : 'dark')
  }

  // 5. Naive UI 主题 — computed 跟随 theme，主题切换时重建 overrides
  const naiveTheme = computed<GlobalThemeOverrides>(() => {
    void theme.value
    return buildNaiveTheme()
  })

  // 6. 初始化
  function init() {
    syncToDOM()
    // 监听系统主题变化（为将来 'auto' 模式预留）
    if (window.matchMedia) {
      window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
        // 目前仅 dark/light 二元切换，auto 模式待后续
      })
    }
  }

  return {
    theme,
    setTheme,
    toggleTheme,
    syncToDOM,
    naiveTheme,
    init,
  }
})
