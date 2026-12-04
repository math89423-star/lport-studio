// frontend/src/core/composables/useShortcuts.ts

import { onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'

export interface ShortcutConfig {
    key: string
    ctrl?: boolean
    shift?: boolean
    alt?: boolean
    handler: () => void | Promise<void>
    description?: string
    scope?: string[] // 限定在哪些页面生效
}

const shortcuts = new Map<string, ShortcutConfig>()
let isListening = false

export function useShortcuts() {
    const router = useRouter()

    // 注册快捷键
    function register(config: ShortcutConfig) {
        const key = buildShortcutKey(config)
        shortcuts.set(key, config)
    }

    // 注销快捷键
    function unregister(config: Partial<ShortcutConfig>) {
        const key = buildShortcutKey(config as ShortcutConfig)
        shortcuts.delete(key)
    }

    // 构建快捷键标识
    function buildShortcutKey(config: Partial<ShortcutConfig>): string {
        const parts: string[] = []
        if (config.ctrl) parts.push('ctrl')
        if (config.shift) parts.push('shift')
        if (config.alt) parts.push('alt')
        parts.push(config.key?.toLowerCase() || '')
        return parts.join('+')
    }

    // 键盘事件处理
    function handleKeyDown(event: KeyboardEvent) {
        // 忽略输入框内的快捷键
        const target = event.target as HTMLElement
        if (
            target.tagName === 'INPUT' ||
            target.tagName === 'TEXTAREA' ||
            target.isContentEditable
        ) {
            // 但允许 Ctrl+Enter 等特殊快捷键
            if (!(event.ctrlKey && event.key === 'Enter')) {
                return
            }
        }

        // 构建当前按键组合
        const key = buildShortcutKey({
            ctrl: event.ctrlKey,
            shift: event.shiftKey,
            alt: event.altKey,
            key: event.key
        })

        // 查找匹配的快捷键
        const shortcut = shortcuts.get(key)
        if (!shortcut) return

        // 检查作用域
        const currentRoute = router.currentRoute.value
        if (shortcut.scope && shortcut.scope.length > 0) {
            const routeName = currentRoute.name as string
            if (!shortcut.scope.includes(routeName)) {
                return
            }
        }

        // 阻止默认行为并执行处理函数
        event.preventDefault()
        shortcut.handler()
    }

    // 启动监听
    function startListening() {
        if (isListening) return
        document.addEventListener('keydown', handleKeyDown)
        isListening = true
    }

    // 停止监听
    function stopListening() {
        if (!isListening) return
        document.removeEventListener('keydown', handleKeyDown)
        isListening = false
    }

    // 获取所有快捷键（用于命令面板展示）
    function getAllShortcuts(): ShortcutConfig[] {
        return Array.from(shortcuts.values())
    }

    return {
        register,
        unregister,
        startListening,
        stopListening,
        getAllShortcuts
    }
}

// 全局快捷键注册（在 main.ts 中调用）
export function setupGlobalShortcuts() {
    const { register, startListening } = useShortcuts()

    // Ctrl+K: 打开命令面板
    register({
        key: 'k',
        ctrl: true,
        description: '打开命令面板',
        handler: () => {
            window.dispatchEvent(new CustomEvent('open-command-palette'))
        }
    })

    // Ctrl+/: 打开 AI 副驾
    register({
        key: '/',
        ctrl: true,
        description: '打开 AI 副驾',
        handler: () => {
            window.dispatchEvent(new CustomEvent('toggle-copilot'))
        }
    })

    // 左箭头: 上一张图像（仅在画廊页面）
    register({
        key: 'ArrowLeft',
        description: '上一张图像',
        scope: ['library'],
        handler: () => {
            window.dispatchEvent(new CustomEvent('navigate-image', { detail: 'prev' }))
        }
    })

    // 右箭头: 下一张图像（仅在画廊页面）
    register({
        key: 'ArrowRight',
        description: '下一张图像',
        scope: ['library'],
        handler: () => {
            window.dispatchEvent(new CustomEvent('navigate-image', { detail: 'next' }))
        }
    })

    // 空格: 全屏查看图像（仅在画廊页面）
    register({
        key: ' ',
        description: '全屏查看',
        scope: ['library'],
        handler: () => {
            window.dispatchEvent(new CustomEvent('toggle-fullscreen'))
        }
    })

    // Esc: 关闭弹窗/侧边栏
    register({
        key: 'Escape',
        description: '关闭弹窗',
        handler: () => {
            window.dispatchEvent(new CustomEvent('close-overlay'))
        }
    })

    // 启动监听
    startListening()
}