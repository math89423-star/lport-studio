<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { NModal, NInput, NScrollbar } from 'naive-ui'
import { Search, Home, Factory, PencilRuler, Store, Archive, Clock, Settings, Sparkles } from 'lucide-vue-next'
import { useShortcuts } from '@/core/composables/useShortcuts'

const router = useRouter()
const { getAllShortcuts } = useShortcuts()

const visible = ref(false)
const searchQuery = ref('')
const selectedIndex = ref(0)
const inputRef = ref<HTMLInputElement>()

// 命令列表
interface Command {
    id: string
    label: string
    description?: string
    icon?: any
    shortcut?: string
    handler: () => void
}

const commands = computed<Command[]>(() => {
    const list: Command[] = [
        // 导航命令
        {
            id: 'nav-home',
            label: '前往主页',
            icon: Home,
            handler: () => router.push('/')
        },
        {
            id: 'nav-workbench',
            label: '前往深度工作站',
            icon: Factory,
            handler: () => router.push('/workbench')
        },
        {
            id: 'nav-scanner-params',
            label: '模板参数',
            icon: PencilRuler,
            handler: () => router.push('/scanner/params')
        },
        {
            id: 'nav-templates',
            label: '前往模版大盘',
            icon: Store,
            handler: () => router.push('/templates')
        },
        {
            id: 'nav-assets',
            label: '前往资源管理',
            icon: Archive,
            handler: () => router.push('/assets')
        },
        {
            id: 'nav-library',
            label: '前往历史画廊',
            icon: Clock,
            handler: () => router.push('/library')
        },
        {
            id: 'nav-settings',
            label: '前往系统设置',
            icon: Settings,
            handler: () => router.push('/settings')
        },

        // 功能命令
        {
            id: 'toggle-copilot',
            label: '打开 AI 副驾',
            icon: Sparkles,
            shortcut: 'Ctrl+/',
            handler: () => window.dispatchEvent(new CustomEvent('toggle-copilot'))
        }
    ]

    // 添加快捷键命令
    const shortcuts = getAllShortcuts()
    shortcuts.forEach(shortcut => {
        if (shortcut.description && !list.find(c => c.label === shortcut.description)) {
            list.push({
                id: `shortcut-${shortcut.key}`,
                label: shortcut.description,
                icon: Search,
                shortcut: buildShortcutLabel(shortcut),
                handler: shortcut.handler
            })
        }
    })

    return list
})

// 过滤后的命令
const filteredCommands = computed(() => {
    if (!searchQuery.value) return commands.value

    const query = searchQuery.value.toLowerCase()
    return commands.value.filter(cmd =>
        cmd.label.toLowerCase().includes(query) ||
        cmd.description?.toLowerCase().includes(query)
    )
})

// 构建快捷键标签
function buildShortcutLabel(shortcut: any): string {
    const parts: string[] = []
    if (shortcut.ctrl) parts.push('Ctrl')
    if (shortcut.shift) parts.push('Shift')
    if (shortcut.alt) parts.push('Alt')
    parts.push(shortcut.key.toUpperCase())
    return parts.join('+')
}

// 打开面板
function open() {
    visible.value = true
    searchQuery.value = ''
    selectedIndex.value = 0
    nextTick(() => {
        inputRef.value?.focus()
    })
}

// 关闭面板
function close() {
    visible.value = false
}

// 执行命令
function executeCommand(command: Command) {
    command.handler()
    close()
}

// 键盘导航
function handleKeyDown(event: KeyboardEvent) {
    if (event.key === 'ArrowDown') {
        event.preventDefault()
        selectedIndex.value = Math.min(selectedIndex.value + 1, filteredCommands.value.length - 1)
    } else if (event.key === 'ArrowUp') {
        event.preventDefault()
        selectedIndex.value = Math.max(selectedIndex.value - 1, 0)
    } else if (event.key === 'Enter') {
        event.preventDefault()
        const command = filteredCommands.value[selectedIndex.value]
        if (command) executeCommand(command)
    } else if (event.key === 'Escape') {
        event.preventDefault()
        close()
    }
}

// 监听搜索变化，重置选中索引
watch(searchQuery, () => {
    selectedIndex.value = 0
})

// 监听打开事件
onMounted(() => {
    window.addEventListener('open-command-palette', open)
    window.addEventListener('close-overlay', close)
})

onUnmounted(() => {
    window.removeEventListener('open-command-palette', open)
    window.removeEventListener('close-overlay', close)
})
</script>

<template>
    <n-modal v-model:show="visible" :mask-closable="true" preset="card" class="command-palette-modal"
             style="width: 600px; max-width: 90vw;" @after-leave="searchQuery = ''">
        <template #header>
            <div class="search-box">
                <Search :size="20" class="search-icon" />
                <n-input
                    ref="inputRef"
                    v-model:value="searchQuery"
                    placeholder="输入命令或搜索..."
                    :bordered="false"
                    size="large"
                    @keydown="handleKeyDown"
                />
                <span class="hint">Esc 关闭</span>
            </div>
        </template>

        <n-scrollbar style="max-height: 400px;">
            <div class="command-list">
                <div
                    v-for="(command, index) in filteredCommands"
                    :key="command.id"
                    :class="['command-item', { selected: index === selectedIndex }]"
                    @click="executeCommand(command)"
                    @mouseenter="selectedIndex = index"
                >
                    <component :is="command.icon" v-if="command.icon" :size="20" class="command-icon" />
                    <div class="command-content">
                        <div class="command-label">{{ command.label }}</div>
                        <div v-if="command.description" class="command-description">
                            {{ command.description }}
                        </div>
                    </div>
                    <span v-if="command.shortcut" class="command-shortcut">
                        {{ command.shortcut }}
                    </span>
                </div>

                <!-- 空状态 -->
                <div v-if="filteredCommands.length === 0" class="empty-state">
                    <Search :size="48" class="empty-icon" />
                    <div class="empty-text">未找到匹配的命令</div>
                </div>
            </div>
        </n-scrollbar>
    </n-modal>
</template>

<style scoped>
.search-box {
    display: flex;
    align-items: center;
    gap: 12px;
}

.search-icon {
    color: var(--n-text-color);
    flex-shrink: 0;
}

.hint {
    font-size: 12px;
    color: var(--n-text-color-3);
    padding: 4px 8px;
    background: rgba(255, 255, 255, 0.05);
    border-radius: 4px;
    flex-shrink: 0;
}

.command-list {
    padding: 8px;
}

.command-item {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 12px 16px;
    border-radius: 8px;
    cursor: pointer;
    transition: all 0.2s;
}

.command-item:hover,
.command-item.selected {
    background: var(--color-brand-primary-soft);
}

.command-icon {
    color: var(--n-text-color);
    flex-shrink: 0;
}

.command-content {
    flex: 1;
    min-width: 0;
}

.command-label {
    color: var(--n-text-color);
    font-size: 14px;
    font-weight: 500;
}

.command-description {
    color: var(--n-text-color-3);
    font-size: 12px;
    margin-top: 2px;
}

.command-shortcut {
    font-size: 12px;
    color: var(--n-text-color-3);
    padding: 4px 8px;
    background: rgba(255, 255, 255, 0.05);
    border-radius: 4px;
    flex-shrink: 0;
}

.empty-state {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 40px 20px;
    color: var(--n-text-color-3);
}

.empty-icon {
    margin-bottom: 12px;
    opacity: 0.5;
}

.empty-text {
    font-size: 14px;
}
</style>