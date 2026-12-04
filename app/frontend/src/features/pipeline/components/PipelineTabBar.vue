<template>
  <div class="tab-bar">
    <div class="tabs-container">
      <div
        v-for="tab in tabs"
        :key="tab.id"
        class="tab-item"
        :class="{
          active: tab.id === activeTabId
        }"
        @click="onTabClick(tab.id)"
      >
        <span class="tab-icon">
          <Pencil v-if="tab.type === 'draft'" :size="12" />
          <Loader v-else-if="tabStatus(tab) === 'running'" :size="12" class="spin" />
          <CircleCheck v-else-if="tabStatus(tab) === 'completed'" :size="12" class="icon-success" />
          <CircleX v-else-if="tabStatus(tab) === 'failed'" :size="12" class="icon-error" />
          <CircleAlert v-else-if="tabStatus(tab) === 'cancelled'" :size="12" class="icon-cancelled" />
          <Clock v-else :size="12" class="icon-pending" />
        </span>
        <span class="tab-label">
          {{ tab.label }}<span v-if="tab.type === 'draft' && isDirty" class="dirty-mark"> *</span>
        </span>
        <button
          v-if="tab.type !== 'draft'"
          class="tab-close"
          @click.stop="emit('close-tab', tab.id)"
        >
          <X :size="10" />
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { Pencil, X, Loader, CircleCheck, CircleX, CircleAlert, Clock } from 'lucide-vue-next'
import type { CanvasTab, QueueItem } from '../types'

interface Props {
  tabs: CanvasTab[]
  activeTabId: string
  queueItems: QueueItem[]
  isDirty?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  isDirty: false
})
const emit = defineEmits<{
  (e: 'switch-tab', tabId: string): void
  (e: 'close-tab', tabId: string): void
}>()

function tabStatus(tab: CanvasTab): string | undefined {
  if (!tab.queueItemId) return undefined
  return props.queueItems.find(i => i.id === tab.queueItemId)?.status
}

let lastClickTime = 0
const CLICK_DEBOUNCE = 300

function onTabClick(tabId: string) {
  const now = Date.now()
  if (now - lastClickTime < CLICK_DEBOUNCE) return
  lastClickTime = now
  emit('switch-tab', tabId)
}
</script>

<style scoped>
.tab-bar {
  display: flex;
  align-items: stretch;
  background: rgba(0, 0, 0, 0.4);
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  min-height: 32px;
  overflow: hidden;
}

.tabs-container {
  display: flex;
  align-items: stretch;
  overflow-x: auto;
  flex: 1;
  gap: 0;
}

.tabs-container::-webkit-scrollbar {
  height: 2px;
}
.tabs-container::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.08);
  border-radius: 1px;
}

.tab-item {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  font-size: 11px;
  color: var(--color-text-tertiary, #888);
  background: transparent;
  border-right: 1px solid var(--color-border-card);
  cursor: pointer;
  user-select: none;
  white-space: nowrap;
  transition: background 0.15s, color 0.15s;
  position: relative;
  flex-shrink: 0;
  min-width: 0;
}

.tab-item:hover {
  background: var(--color-interact-hover);
  color: var(--color-text-body);
}

.tab-item.active {
  background: var(--color-brand-primary-soft);
  color: var(--color-text-heading);
}

.tab-item.active::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  height: 2px;
  background: var(--color-brand-primary);
}

.tab-item.switching {
  animation: tab-pulse 0.3s ease-in-out;
}

@keyframes tab-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.tab-icon {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.tab-label {
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 140px;
}

.dirty-mark {
  color: #f59e0b;
  font-weight: bold;
}

.tab-close {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  border-radius: 3px;
  border: none;
  background: transparent;
  color: rgba(255, 255, 255, 0.3);
  cursor: pointer;
  flex-shrink: 0;
  opacity: 0;
  transition: all 0.15s;
}

.tab-item:hover .tab-close {
  opacity: 1;
}

.tab-close:hover {
  background: rgba(239, 68, 68, 0.2);
  color: #f87171;
}

.icon-success { color: var(--color-status-success); }
.icon-error { color: var(--color-status-error); }
.icon-cancelled { color: var(--color-status-warning); }
.icon-pending { color: var(--color-text-muted); }

.spin {
  color: var(--color-brand-primary);
  animation: tab-spin 1s linear infinite;
}

@keyframes tab-spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
