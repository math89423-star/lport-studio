<template>
  <Teleport to="body">
    <div
      v-if="visible"
      class="palette-context-menu"
      :style="{ left: `${x}px`, top: `${y}px` }"
      @click.stop
      @contextmenu.prevent
    >
      <template v-for="(item, idx) in items" :key="idx">
        <div v-if="item.divider" class="menu-divider" />
        <button
          v-else
          class="menu-item"
          :class="{ danger: item.danger, disabled: item.disabled }"
          :disabled="item.disabled"
          @click="onItemClick(item)"
        >
          <component v-if="item.icon" :is="item.icon" :size="14" class="menu-icon" />
          <span class="menu-label">{{ item.label }}</span>
          <span v-if="item.hint" class="menu-hint">{{ item.hint }}</span>
        </button>
      </template>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { onMounted, onBeforeUnmount, watch } from 'vue'

export interface ContextMenuItem {
  label?: string
  icon?: any
  danger?: boolean
  disabled?: boolean
  hint?: string
  divider?: boolean
  onClick?: () => void
}

interface Props {
  visible: boolean
  x: number
  y: number
  items: ContextMenuItem[]
}

interface Emits {
  (e: 'close'): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

function onItemClick(item: ContextMenuItem) {
  if (item.disabled) return
  item.onClick?.()
  emit('close')
}

function onDocClick() {
  if (props.visible) emit('close')
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && props.visible) emit('close')
}

onMounted(() => {
  document.addEventListener('click', onDocClick)
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onDocClick)
  document.removeEventListener('keydown', onKeydown)
})

watch(() => props.visible, v => {
  // 防止右键菜单在视口外
  if (v) {
    // 下一帧微调位置（让渲染完成后再 clamp）
    requestAnimationFrame(() => {
      const el = document.querySelector('.palette-context-menu') as HTMLElement | null
      if (!el) return
      const rect = el.getBoundingClientRect()
      const vw = window.innerWidth
      const vh = window.innerHeight
      if (rect.right > vw) el.style.left = `${Math.max(8, vw - rect.width - 8)}px`
      if (rect.bottom > vh) el.style.top = `${Math.max(8, vh - rect.height - 8)}px`
    })
  }
})
</script>

<style scoped>
.palette-context-menu {
  position: fixed;
  z-index: 10000;
  min-width: 180px;
  background: var(--color-surface-card);
  backdrop-filter: blur(var(--blur-md));
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: var(--radius-md);
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.6), 0 0 0 1px var(--color-brand-primary-soft);
  padding: 4px;
  user-select: none;
}

.menu-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 6px 10px;
  border: none;
  background: transparent;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  text-align: left;
  cursor: pointer;
  border-radius: var(--radius-sm);
  transition: all var(--transition-fast);
}

.menu-item:hover:not(.disabled) {
  background: var(--color-brand-primary-soft);
  color: var(--color-text-primary);
}

.menu-item.danger {
  color: #fca5a5;
}

.menu-item.danger:hover:not(.disabled) {
  background: rgba(239, 68, 68, 0.18);
  color: #fecaca;
}

.menu-item.disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.menu-icon {
  flex-shrink: 0;
}

.menu-label {
  flex: 1;
}

.menu-hint {
  font-size: var(--font-size-xs);
  color: var(--color-text-quaternary);
  font-family: var(--font-family-mono);
}

.menu-divider {
  height: 1px;
  margin: 4px 2px;
  background: rgba(255, 255, 255, 0.08);
}
</style>
