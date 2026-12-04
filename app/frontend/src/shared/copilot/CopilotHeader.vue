<!-- shared/copilot/CopilotHeader.vue — 共享会话标题栏 (Pipeline + Creative 共用) -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import type { ChatSession } from './types'
import { Sparkles, ClipboardList, Plus, Trash2, Brain, Image, ChevronDown, Check } from 'lucide-vue-next'

interface LLMConfigItem {
  id?: number | string
  name?: string
  model?: string
  enabled?: boolean
  provider: string
}

interface Props {
  currentSession: ChatSession | null
  title?: string
  llmConfigs?: LLMConfigItem[]
  vlmConfigs?: LLMConfigItem[]
}

interface Emits {
  (e: 'new-session'): void
  (e: 'clear-session'): void
  (e: 'open-session-list'): void
  (e: 'update-title', title: string): void
  (e: 'switch-llm', id: number | string): void
  (e: 'switch-vlm', id: number | string): void
}

const props = withDefaults(defineProps<Props>(), {
  llmConfigs: () => [],
  vlmConfigs: () => [],
})
const emit = defineEmits<Emits>()

const editingTitle = ref(false)
const editingTitleValue = ref('')

function startEditTitle() {
  if (!props.currentSession) return
  editingTitle.value = true
  editingTitleValue.value = props.currentSession.title
}

function saveTitle() {
  if (!editingTitle.value || !props.currentSession) return
  const newTitle = editingTitleValue.value.trim()
  if (newTitle && newTitle !== props.currentSession.title) {
    emit('update-title', newTitle)
  }
  editingTitle.value = false
  editingTitleValue.value = ''
}

function cancelEditTitle() {
  editingTitle.value = false
  editingTitleValue.value = ''
}

// ── LLM 切换下拉 ──
const showLlmDropdown = ref(false)
const llmBtnRef = ref<HTMLElement | null>(null)
const llmDropdownStyle = ref<Record<string, string>>({})

function toggleLlmDropdown() {
  if (!showLlmDropdown.value && llmBtnRef.value) {
    const rect = llmBtnRef.value.getBoundingClientRect()
    llmDropdownStyle.value = {
      position: 'fixed',
      top: rect.bottom + 4 + 'px',
      right: (window.innerWidth - rect.right) + 'px',
    }
  }
  showLlmDropdown.value = !showLlmDropdown.value
  showVlmDropdown.value = false
}

function closeLlmDropdown() {
  showLlmDropdown.value = false
}

const activeLlmLabel = computed(() => {
  const active = props.llmConfigs.find((c) => c.enabled)
  if (active) return active.model || active.name || '未命名'
  return '选择 LLM'
})

// ── VLM 切换下拉 ──
const showVlmDropdown = ref(false)
const vlmBtnRef = ref<HTMLElement | null>(null)
const vlmDropdownStyle = ref<Record<string, string>>({})

function toggleVlmDropdown() {
  if (!showVlmDropdown.value && vlmBtnRef.value) {
    const rect = vlmBtnRef.value.getBoundingClientRect()
    vlmDropdownStyle.value = {
      position: 'fixed',
      top: rect.bottom + 4 + 'px',
      right: (window.innerWidth - rect.right) + 'px',
    }
  }
  showVlmDropdown.value = !showVlmDropdown.value
  showLlmDropdown.value = false
}

function closeVlmDropdown() {
  showVlmDropdown.value = false
}

const activeVlmLabel = computed(() => {
  const active = props.vlmConfigs.find((c) => c.enabled)
  if (active) return active.model || active.name || '未命名'
  return '选择 VLM'
})
</script>

<template>
  <div class="copilot-header">
    <button class="action-btn session-list-btn" @click="emit('open-session-list')" title="历史会话">
      <ClipboardList :size="16" />
    </button>
    <div class="header-title">
      <span class="title-icon"><Sparkles :size="18" /></span>
      <div class="title-content">
        <span v-if="title" class="title-text">{{ title }}</span>
        <input
          v-if="editingTitle"
          v-model="editingTitleValue"
          class="title-input"
          @click.stop
          @keyup.enter="saveTitle"
          @keyup.esc="cancelEditTitle"
          @blur="saveTitle"
          autofocus
        />
        <span
          v-else-if="currentSession"
          class="session-title"
          @click="startEditTitle"
          title="点击编辑会话标题"
        >
          {{ currentSession.title }}
        </span>
      </div>
    </div>
    <div class="header-actions">
      <!-- LLM 快速切换 -->
      <div class="model-switcher" v-if="llmConfigs.length > 0">
        <button ref="llmBtnRef" class="model-switch-btn" @click="toggleLlmDropdown" title="切换 LLM 配置">
          <Brain :size="14" />
          <span class="model-name">{{ activeLlmLabel }}</span>
          <ChevronDown :size="12" class="model-chevron" />
        </button>
        <Teleport to="body">
          <div v-if="showLlmDropdown" class="model-dropdown" :style="llmDropdownStyle" @click.self="closeLlmDropdown">
            <div
              v-for="cfg in llmConfigs"
              :key="cfg.id"
              :class="['model-dropdown-item', { active: cfg.enabled }]"
              @click="emit('switch-llm', cfg.id!); closeLlmDropdown()"
            >
              <span class="model-item-label">{{ cfg.name || cfg.model }}</span>
              <span v-if="cfg.name && cfg.name !== cfg.model" class="model-item-model">{{ cfg.model }}</span>
              <Check v-if="cfg.enabled" :size="14" class="model-item-check" />
            </div>
          </div>
        </Teleport>
      </div>

      <!-- VLM 快速切换 -->
      <div class="model-switcher" v-if="vlmConfigs.length > 0">
        <button ref="vlmBtnRef" class="model-switch-btn" @click="toggleVlmDropdown" title="切换 VLM 配置">
          <Image :size="14" />
          <span class="model-name">{{ activeVlmLabel }}</span>
          <ChevronDown :size="12" class="model-chevron" />
        </button>
        <Teleport to="body">
          <div v-if="showVlmDropdown" class="model-dropdown" :style="vlmDropdownStyle" @click.self="closeVlmDropdown">
            <div
              v-for="cfg in vlmConfigs"
              :key="cfg.id"
              :class="['model-dropdown-item', { active: cfg.enabled }]"
              @click="emit('switch-vlm', cfg.id!); closeVlmDropdown()"
            >
              <span class="model-item-label">{{ cfg.name || cfg.model }}</span>
              <span v-if="cfg.name && cfg.name !== cfg.model" class="model-item-model">{{ cfg.model }}</span>
              <Check v-if="cfg.enabled" :size="14" class="model-item-check" />
            </div>
          </div>
        </Teleport>
      </div>

      <button class="action-btn action-btn--danger" @click="emit('clear-session')" title="清空对话">
        <Trash2 :size="16" />
      </button>
      <button class="action-btn" @click="emit('new-session')" title="新建会话">
        <Plus :size="16" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.copilot-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  padding: 14px 16px;
  border-bottom: 1px solid var(--color-border-subtle);
  background: var(--color-bg-shell);
  gap: 8px;
}

.header-title {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1;
  min-width: 0;
}

.title-icon {
  flex-shrink: 0;
  color: var(--color-brand-primary);
}

.title-content {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 0;
}

.title-text {
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.session-title {
  font-size: 12px;
  color: var(--color-text-tertiary);
  cursor: pointer;
  padding: 2px 6px;
  border-radius: 4px;
  transition: all 0.15s;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.session-title:hover {
  background: var(--color-bg-input);
  color: var(--color-text-secondary);
}

.title-input {
  width: 100%;
  padding: 2px 6px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-brand-primary);
  border-radius: 4px;
  color: var(--color-text-primary);
  font-size: 12px;
  outline: none;
}

.header-actions {
  display: flex;
  gap: 6px;
  align-items: center;
  flex-shrink: 0;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.action-btn {
  width: 30px;
  height: 30px;
  background: transparent;
  border: none;
  color: var(--color-text-tertiary);
  cursor: pointer;
  border-radius: 6px;
  transition: all 0.15s;
  display: flex;
  align-items: center;
  justify-content: center;
}

.action-btn:hover {
  background: var(--color-bg-input);
  color: var(--color-text-primary);
}

.session-list-btn {
  flex-shrink: 0;
}

.action-btn--danger:hover {
  background: rgba(220, 38, 38, 0.12);
  color: #dc2626;
}

/* ── LLM/VLM 快速切换 ── */
.model-switcher {
  position: relative;
}

.model-switch-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 0.35rem 0.6rem;
  font-size: 0.75rem;
  max-width: 180px;
  overflow: hidden;
  background: transparent;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  color: var(--color-text-secondary);
  cursor: pointer;
  transition: all 0.15s;
  white-space: nowrap;
}

.model-switch-btn:hover {
  background: var(--color-bg-input);
  border-color: var(--color-border-default);
}

.model-name {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 80px;
}

.model-chevron {
  flex-shrink: 0;
  opacity: 0.5;
}

.model-dropdown {
  min-width: 240px;
  max-height: 300px;
  overflow-y: auto;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.3);
  z-index: 9999;
  padding: 4px;
}

.model-dropdown-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 6px;
  cursor: pointer;
  transition: background 0.1s;
}

.model-dropdown-item:hover {
  background: var(--color-bg-input);
}

.model-dropdown-item.active {
  background: var(--color-brand-primary-soft);
}

.model-item-label {
  flex: 1;
  font-size: 0.8rem;
  font-weight: 500;
  color: var(--color-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.model-item-model {
  font-size: 0.7rem;
  color: var(--color-text-tertiary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.model-item-check {
  flex-shrink: 0;
  color: var(--color-brand-primary);
}
</style>
