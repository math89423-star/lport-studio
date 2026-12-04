<!-- shared/copilot/CommandInput.vue — 共享消息输入组件 (Pipeline + Creative 共用) -->
<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue'
import { Send, Search, Trash2, Minimize2, HelpCircle, CornerDownLeft, PenTool } from 'lucide-vue-next'

interface Command {
  name: string
  description: string
  icon: 'search' | 'clear' | 'compact' | 'help' | 'draw'
}

interface Props {
  modelValue: string
  disabled?: boolean
  placeholder?: string
}

interface Emits {
  (e: 'update:modelValue', value: string): void
  (e: 'send'): void
}

const props = withDefaults(defineProps<Props>(), {
  disabled: false,
  placeholder: '输入消息... (Enter 发送)',
})

const emit = defineEmits<Emits>()

const COMMANDS: Command[] = [
  { name: '/search', description: '查询资料库（标签/角色/画师）', icon: 'search' },
  { name: '/clear', description: '清空对话，开始新会话', icon: 'clear' },
  { name: '/compact', description: '压缩上下文，节省 token', icon: 'compact' },
  { name: '/help', description: '显示可用命令列表', icon: 'help' },
  { name: '/draw', description: '强制进入创作模式，直接构建意图创作器', icon: 'draw' },
]

const textareaRef = ref<HTMLTextAreaElement | null>(null)
const isFocused = ref(false)

// ── 斜杠命令下拉状态 ──
const selectedIndex = ref(0)
/** 选中命令后阻止同一次 Enter 触发发送 — 让用户继续输入参数 */
const suppressSend = ref(false)

const showCommands = computed(() => {
  const val = props.modelValue
  // 输入以 / 开头，且没有空格（用户仍在输入命令名）
  if (!val.startsWith('/')) return false
  // 如果已经有空格，用户已进入参数输入阶段 — 仍然显示但不过滤
  return true
})

const commandPrefix = computed(() => {
  const val = props.modelValue
  const spaceIdx = val.indexOf(' ')
  return spaceIdx >= 0 ? val.slice(0, spaceIdx) : val
})

const filteredCommands = computed(() => {
  const prefix = commandPrefix.value.toLowerCase()
  return COMMANDS.filter(c => c.name.startsWith(prefix) || c.name === prefix)
})

// 当选中的 index 超出范围时重置
watch(filteredCommands, () => {
  if (selectedIndex.value >= filteredCommands.value.length) {
    selectedIndex.value = Math.max(0, filteredCommands.value.length - 1)
  }
})

function handleInput(e: Event) {
  const target = e.target as HTMLTextAreaElement
  emit('update:modelValue', target.value)
  selectedIndex.value = 0
  suppressSend.value = false
  autoResize()
}

function handleSend() {
  if (props.disabled || !props.modelValue.trim()) return
  // 刚选中命令下拉项 — 不发送，让用户继续输入参数
  if (suppressSend.value) {
    suppressSend.value = false
    return
  }
  emit('send')
}

function selectCommand(cmd: Command) {
  // 补全命令 + 尾部空格，方便用户直接输入参数
  emit('update:modelValue', cmd.name + ' ')
  selectedIndex.value = 0
  // /search 需要参数 — 阻止同一次 Enter 发送，让用户继续输入
  suppressSend.value = cmd.name === '/search' || cmd.name === '/draw'
  nextTick(() => {
    textareaRef.value?.focus()
  })
}

function handleCommandKeydown(e: KeyboardEvent) {
  if (!showCommands.value || filteredCommands.value.length === 0) return

  switch (e.key) {
    case 'ArrowDown':
      e.preventDefault()
      selectedIndex.value = Math.min(selectedIndex.value + 1, filteredCommands.value.length - 1)
      break
    case 'ArrowUp':
      e.preventDefault()
      selectedIndex.value = Math.max(selectedIndex.value - 1, 0)
      break
    case 'Enter':
    case 'Tab':
      if (filteredCommands.value.length > 0) {
        e.preventDefault()
        selectCommand(filteredCommands.value[selectedIndex.value])
      }
      break
    case 'Escape':
      e.preventDefault()
      // 清掉 / 前缀，关闭下拉
      emit('update:modelValue', '')
      selectedIndex.value = 0
      break
  }
}

function autoResize() {
  nextTick(() => {
    if (!textareaRef.value) return
    textareaRef.value.style.height = 'auto'
    textareaRef.value.style.height = textareaRef.value.scrollHeight + 'px'
  })
}

// 暴露 focus/blur 方法供外部调用
function focus() {
  nextTick(() => textareaRef.value?.focus())
}

defineExpose({ focus })

watch(() => props.modelValue, autoResize)
</script>

<template>
  <div class="command-input">
    <div class="input-wrapper">
      <!-- 斜杠命令下拉 -->
      <Transition name="cmd-drop">
        <div v-if="showCommands && filteredCommands.length > 0" class="slash-commands">
          <div
            v-for="(cmd, idx) in filteredCommands"
            :key="cmd.name"
            class="cmd-item"
            :class="{ selected: idx === selectedIndex }"
            @mousedown.prevent="selectCommand(cmd)"
            @mouseenter="selectedIndex = idx"
          >
            <div class="cmd-icon">
              <Search v-if="cmd.icon === 'search'" :size="14" />
              <Trash2 v-else-if="cmd.icon === 'clear'" :size="14" />
              <Minimize2 v-else-if="cmd.icon === 'compact'" :size="14" />
              <HelpCircle v-else-if="cmd.icon === 'help'" :size="14" />
              <PenTool v-else-if="cmd.icon === 'draw'" :size="14" />
            </div>
            <div class="cmd-body">
              <span class="cmd-name">{{ cmd.name }}</span>
              <span class="cmd-desc">{{ cmd.description }}</span>
            </div>
            <div class="cmd-hint">
              <CornerDownLeft :size="10" />
            </div>
          </div>
        </div>
      </Transition>
      <textarea
        ref="textareaRef"
        :value="modelValue"
        :placeholder="placeholder"
        class="input-textarea"
        :disabled="disabled"
        rows="1"
        @input="handleInput"
        @focus="isFocused = true"
        @blur="isFocused = false"
        @keydown.enter.exact.prevent="handleSend"
        @keydown.shift.enter.exact="emit('update:modelValue', modelValue + '\n')"
        @keydown="handleCommandKeydown"
      ></textarea>
      <button class="send-btn" :disabled="disabled || !modelValue.trim()" @click="handleSend" title="发送">
        <Send :size="16" />
      </button>
    </div>
    <div class="input-hint">
      <span class="hint-item">输入 <kbd>/</kbd> 查看命令</span>
      <span class="hint-item"><kbd>Enter</kbd> 发送</span>
      <span class="hint-item"><kbd>Shift + Enter</kbd> 换行</span>
    </div>
  </div>
</template>

<style scoped>
.command-input {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.input-wrapper {
  display: flex;
  gap: 8px;
  align-items: flex-end;
  position: relative;
}

/* ── 斜杠命令下拉 ── */
.slash-commands {
  position: absolute;
  bottom: calc(100% + 6px);
  left: 0;
  right: 50px; /* 留出发送按钮宽度 */
  background: var(--color-bg-elevated, #1e1e2e);
  border: 1px solid var(--color-border-default, #333);
  border-radius: 10px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
  z-index: 50;
  overflow: hidden;
  padding: 4px;
}

.cmd-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 6px;
  cursor: pointer;
  transition: background 0.1s;
}

.cmd-item:hover,
.cmd-item.selected {
  background: var(--color-brand-primary-soft);
}

.cmd-icon {
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-bg-input, #252536);
  border-radius: 6px;
  color: var(--color-text-secondary, #aaa);
  flex-shrink: 0;
}

.cmd-item.selected .cmd-icon {
  color: var(--color-brand-primary, #6c8cff);
}

.cmd-body {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.cmd-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary, #eee);
  font-family: monospace;
}

.cmd-desc {
  font-size: 11px;
  color: var(--color-text-tertiary, #888);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.cmd-hint {
  margin-left: auto;
  color: var(--color-text-tertiary, #666);
  opacity: 0;
  transition: opacity 0.1s;
  flex-shrink: 0;
}

.cmd-item.selected .cmd-hint {
  opacity: 0.6;
}

/* ── 下拉过渡动画 ── */
.cmd-drop-enter-active,
.cmd-drop-leave-active {
  transition: opacity 0.12s ease, transform 0.12s ease;
}
.cmd-drop-enter-from,
.cmd-drop-leave-to {
  opacity: 0;
  transform: translateY(4px);
}

.input-textarea {
  flex: 1;
  padding: 10px 14px;
  background: var(--color-bg-input);
  border: 1.5px solid var(--color-border-default);
  border-radius: 10px;
  color: var(--color-text-primary);
  font-size: 13px;
  line-height: 1.6;
  transition: border-color 0.15s, box-shadow 0.15s;
  resize: vertical;
  min-height: 42px;
  max-height: 160px;
  overflow-y: auto;
  font-family: inherit;
}

.input-textarea::placeholder {
  color: var(--color-text-tertiary);
}

.input-textarea:focus {
  outline: none;
  border-color: var(--color-brand-primary);
  box-shadow: 0 0 0 3px var(--color-brand-primary-soft);
}

.input-textarea:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.send-btn {
  width: 42px;
  height: 42px;
  background: var(--color-brand-primary);
  border: none;
  border-radius: 10px;
  color: var(--color-text-on-brand);
  cursor: pointer;
  transition: all 0.15s;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.send-btn:hover:not(:disabled) {
  background: var(--color-brand-primary-hover);
  transform: translateY(-1px);
}

.send-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.input-hint {
  display: flex;
  gap: 12px;
  font-size: 11px;
  color: var(--color-text-tertiary);
  padding: 0 4px;
}

.hint-item {
  display: flex;
  align-items: center;
  gap: 4px;
}

.hint-item kbd {
  padding: 1px 5px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-subtle);
  border-radius: 3px;
  font-size: 10px;
  font-family: monospace;
}
</style>
