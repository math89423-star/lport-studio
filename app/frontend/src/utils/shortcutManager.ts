// 快捷键配置类型
export interface ShortcutConfig {
  key: string
  ctrl?: boolean
  shift?: boolean
  alt?: boolean
  meta?: boolean
  description: string
  handler: () => void
  scope?: string
  priority?: number
}

// 快捷键管理器
export class ShortcutManager {
  private shortcuts: Map<string, ShortcutConfig[]> = new Map()
  private activeScope: string = 'global'
  private listeners: Map<string, (e: KeyboardEvent) => void> = new Map()

  constructor() {
    this.init()
  }

  private init() {
    window.addEventListener('keydown', this.handleKeyDown.bind(this))
  }

  private getShortcutKey(config: ShortcutConfig): string {
    const parts: string[] = []
    if (config.ctrl) parts.push('ctrl')
    if (config.shift) parts.push('shift')
    if (config.alt) parts.push('alt')
    if (config.meta) parts.push('meta')
    parts.push(config.key.toLowerCase())
    return parts.join('+')
  }

  private matchesEvent(config: ShortcutConfig, e: KeyboardEvent): boolean {
    const keyMatch = e.key.toLowerCase() === config.key.toLowerCase()
    const ctrlMatch = config.ctrl ? e.ctrlKey || e.metaKey : !e.ctrlKey && !e.metaKey
    const shiftMatch = config.shift ? e.shiftKey : !e.shiftKey
    const altMatch = config.alt ? e.altKey : !e.altKey

    return keyMatch && ctrlMatch && shiftMatch && altMatch
  }

  private handleKeyDown(e: KeyboardEvent) {
    // 忽略输入框中的快捷键
    const target = e.target as HTMLElement
    if (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable) {
      return
    }

    // 获取当前作用域的快捷键
    const scopeShortcuts = this.shortcuts.get(this.activeScope) || []
    const globalShortcuts = this.shortcuts.get('global') || []
    const allShortcuts = [...scopeShortcuts, ...globalShortcuts]

    // 按优先级排序
    allShortcuts.sort((a, b) => (b.priority || 0) - (a.priority || 0))

    // 查找匹配的快捷键
    for (const config of allShortcuts) {
      if (this.matchesEvent(config, e)) {
        e.preventDefault()
        config.handler()
        break
      }
    }
  }

  register(config: ShortcutConfig) {
    const scope = config.scope || 'global'
    const shortcuts = this.shortcuts.get(scope) || []
    shortcuts.push(config)
    this.shortcuts.set(scope, shortcuts)
  }

  unregister(key: string, scope: string = 'global') {
    const shortcuts = this.shortcuts.get(scope)
    if (shortcuts) {
      const filtered = shortcuts.filter(s => this.getShortcutKey(s) !== key)
      this.shortcuts.set(scope, filtered)
    }
  }

  setScope(scope: string) {
    this.activeScope = scope
  }

  getScope(): string {
    return this.activeScope
  }

  getAllShortcuts(): { scope: string; shortcuts: ShortcutConfig[] }[] {
    const result: { scope: string; shortcuts: ShortcutConfig[] }[] = []
    this.shortcuts.forEach((shortcuts, scope) => {
      result.push({ scope, shortcuts })
    })
    return result
  }

  destroy() {
    window.removeEventListener('keydown', this.handleKeyDown.bind(this))
    this.shortcuts.clear()
  }
}

// 全局快捷键管理器实例
export const shortcutManager = new ShortcutManager()

// Vue 组合式函数
export function useShortcut(config: ShortcutConfig | ShortcutConfig[]) {
  const configs = Array.isArray(config) ? config : [config]

  // 注册快捷键
  configs.forEach(c => shortcutManager.register(c))

  // 组件卸载时注销快捷键
  return () => {
    configs.forEach(c => {
      const key = [
        c.ctrl && 'ctrl',
        c.shift && 'shift',
        c.alt && 'alt',
        c.meta && 'meta',
        c.key.toLowerCase()
      ].filter(Boolean).join('+')
      shortcutManager.unregister(key, c.scope)
    })
  }
}

// 常用快捷键配置
export const commonShortcuts = {
  save: { key: 's', ctrl: true, description: '保存' },
  cancel: { key: 'Escape', description: '取消/关闭' },
  submit: { key: 'Enter', ctrl: true, description: '提交' },
  undo: { key: 'z', ctrl: true, description: '撤销' },
  redo: { key: 'z', ctrl: true, shift: true, description: '重做' },
  copy: { key: 'c', ctrl: true, description: '复制' },
  paste: { key: 'v', ctrl: true, description: '粘贴' },
  delete: { key: 'Delete', description: '删除' },
  search: { key: 'f', ctrl: true, description: '搜索' },
  help: { key: '?', shift: true, description: '帮助' }
}
