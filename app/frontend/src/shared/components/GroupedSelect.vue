<template>
  <div ref="rootRef" class="gs-root">
    <!-- 触发器 -->
    <button
      type="button"
      class="gs-trigger"
      :class="{ 'gs-trigger--open': open }"
      @click="toggle"
      @keydown.escape="open = false"
    >
      <span class="gs-trigger__text" :class="{ 'gs-trigger__text--placeholder': !selectedLabel }">
        {{ selectedLabel || placeholder }}
      </span>
      <ChevronDown :size="16" class="gs-chevron" :class="{ 'gs-chevron--open': open }" />
    </button>

    <!-- 下拉面板 -->
    <Teleport to="body">
      <div
        v-if="open"
        class="gs-panel"
        :style="panelStyle"
      >
        <div class="gs-panel__scroll">
          <template v-for="(group, gi) in groups" :key="gi">
            <!-- 分组头 -->
            <div
              v-if="group.label"
              class="gs-group-header"
              :class="{ 'gs-group-header--first': gi === 0 }"
            >
              {{ group.label }}
            </div>
            <!-- 选项 -->
            <button
              v-for="opt in group.options"
              :key="opt.value"
              type="button"
              class="gs-option"
              :class="{ 'gs-option--selected': modelValue === opt.value }"
              @click="select(opt.value)"
            >
              <span class="gs-option__label">{{ opt.label }}</span>
              <Check
                v-if="modelValue === opt.value"
                :size="15"
                class="gs-option__check"
              />
            </button>
          </template>
        </div>
      </div>
    </Teleport>

    <!-- 点击外部关闭 -->
    <div v-if="open" class="gs-backdrop" @click="open = false" />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { ChevronDown, Check } from '@/components/icons'

export interface GroupedOption {
  value: string
  label: string
}

export interface OptionGroup {
  label?: string
  options: GroupedOption[]
}

const props = defineProps<{
  modelValue: string
  groups: OptionGroup[]
  placeholder?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()

const open = ref(false)
const rootRef = ref<HTMLElement | null>(null)
const panelStyle = ref({ top: '0px', left: '0px', minWidth: '200px' })

const selectedLabel = computed(() => {
  for (const group of props.groups) {
    const found = group.options.find(o => o.value === props.modelValue)
    if (found) return found.label
  }
  return ''
})

function toggle() {
  open.value = !open.value
}

function select(value: string) {
  emit('update:modelValue', value)
  open.value = false
}

function updatePosition() {
  if (!rootRef.value) return
  const rect = rootRef.value.getBoundingClientRect()
  const gap = 6
  const maxPanelH = 340

  let top = rect.bottom + gap
  // 下方空间不足则翻到上方
  if (top + maxPanelH > window.innerHeight && rect.top - maxPanelH - gap > 0) {
    top = rect.top - maxPanelH - gap
  }

  panelStyle.value = {
    top: `${top}px`,
    left: `${rect.left}px`,
    minWidth: `${Math.max(rect.width, 200)}px`,
  }
}

watch(open, (val) => {
  if (val) {
    updatePosition()
    window.addEventListener('resize', updatePosition)
    window.addEventListener('scroll', updatePosition, true)
  } else {
    window.removeEventListener('resize', updatePosition)
    window.removeEventListener('scroll', updatePosition, true)
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', updatePosition)
  window.removeEventListener('scroll', updatePosition, true)
})
</script>

<style scoped>
/* ─── Root ─────────────────────────────────────────────── */
.gs-root {
  position: relative;
}

/* ─── Trigger ──────────────────────────────────────────── */
.gs-trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding: 8px 14px;
  border: 1px solid var(--color-border-input);
  border-radius: 8px;
  background: var(--color-surface-input);
  color: var(--color-text-body);
  font-size: 14px;
  line-height: 1.5;
  cursor: pointer;
  transition: border-color 0.15s, box-shadow 0.15s, background 0.15s;
  outline: none;
}
.gs-trigger:hover {
  border-color: var(--color-border-focus);
  background: var(--color-surface-input-hover);
}
.gs-trigger:focus-visible {
  border-color: var(--color-brand-primary);
  box-shadow: 0 0 0 3px var(--color-brand-primary-soft);
}
.gs-trigger--open {
  border-color: var(--color-brand-primary);
  box-shadow: 0 0 0 3px var(--color-brand-primary-soft);
}

.gs-trigger__text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-body);
}
.gs-trigger__text--placeholder {
  color: var(--color-text-muted);
}

.gs-chevron {
  flex-shrink: 0;
  color: var(--color-text-muted);
  transition: transform 0.2s ease;
}
.gs-chevron--open {
  transform: rotate(180deg);
}

/* ─── Backdrop ─────────────────────────────────────────── */
.gs-backdrop {
  position: fixed;
  inset: 0;
  z-index: 999;
}

/* ─── Panel ────────────────────────────────────────────── */
.gs-panel {
  position: fixed;
  z-index: 1000;
  border: 1px solid var(--color-border-card);
  border-radius: 10px;
  background: var(--color-surface-card);
  box-shadow:
    0 4px 24px rgba(0, 0, 0, 0.38),
    0 0 0 1px var(--color-border-card);
  overflow: hidden;
  animation: gs-slide-in 0.12s ease-out;
}

@keyframes gs-slide-in {
  from {
    opacity: 0;
    transform: translateY(-4px) scale(0.98);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

.gs-panel__scroll {
  max-height: 340px;
  overflow-y: auto;
  padding: 6px;
  /* 滚动条 */
  scrollbar-width: thin;
  scrollbar-color: var(--color-border-card) transparent;
}

/* ─── Group Header ─────────────────────────────────────── */
.gs-group-header {
  padding: 8px 10px 4px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--color-text-muted);
  user-select: none;
  border-top: 1px solid var(--color-border-divider);
  margin-top: 4px;
}
.gs-group-header--first {
  border-top: none;
  margin-top: 0;
}
/* 无 label 的 group（如"未设置"）不显示头 */
.gs-group-header:empty {
  display: none;
}

/* ─── Option ───────────────────────────────────────────── */
.gs-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 7px 10px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--color-text-body);
  font-size: 13.5px;
  line-height: 1.4;
  text-align: left;
  cursor: pointer;
  transition: background 0.1s, color 0.1s;
}
.gs-option:hover {
  background: var(--color-interact-hover);
}
.gs-option:focus-visible {
  outline: 2px solid var(--color-brand-primary);
  outline-offset: -2px;
}

.gs-option--selected {
  color: var(--color-brand-primary);
  background: var(--color-brand-primary-soft);
}
.gs-option--selected:hover {
  background: color-mix(in srgb, var(--color-brand-primary) 18%, transparent);
}

.gs-option__label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.gs-option__check {
  flex-shrink: 0;
  margin-left: 8px;
  opacity: 0.9;
}
</style>
