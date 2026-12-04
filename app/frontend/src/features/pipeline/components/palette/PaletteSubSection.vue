<template>
  <div class="palette-subsection" :class="{ 'is-active': active }">
    <div
      class="subsection-header"
      :class="{ collapsed: subSection.collapsed }"
      @click="onRowClick"
      @contextmenu="onContextMenu"
    >
      <span class="subsection-caret">&#9654;</span>
      <component v-if="isLucideIcon" :is="iconComponent" :size="14" class="subsection-icon" />
      <span v-else class="subsection-icon">{{ subSection.icon }}</span>
      <span class="subsection-name">{{ subSection.name }}</span>
      <span class="subsection-count">{{ subSection.count }}</span>
    </div>

    <div v-show="!subSection.collapsed" class="subsection-content">
      <!-- 直接节点 -->
      <PaletteNodeRow
        v-for="node in subSection.nodes"
        :key="node.definition.type"
        :node="node"
        :is-favorited="favoriteNodeTypes.includes(node.definition.type)"
        @add-node="$emit('add-node', $event)"
        @drag-start="$emit('drag-start', $event)"
        @hover="(n, e) => $emit('hover', n, e)"
        @hover-end="$emit('hover-end')"
        @context-menu="(n, e) => $emit('node-context-menu', n, e)"
        @toggle-favorite="$emit('toggle-favorite', $event)"
      />

      <!-- 递归子分区 -->
      <PaletteSubSection
        v-for="sub in subSection.subSections"
        :key="sub.key"
        :sub-section="sub"
        :level="level + 1"
        :favorite-node-types="favoriteNodeTypes"
        :active-section-key="activeSectionKey"
        @toggle="$emit('toggle', $event)"
        @select="$emit('select', $event)"
        @add-node="$emit('add-node', $event)"
        @drag-start="$emit('drag-start', $event)"
        @hover="(n, e) => $emit('hover', n, e)"
        @hover-end="$emit('hover-end')"
        @node-context-menu="(n, e) => $emit('node-context-menu', n, e)"
        @toggle-favorite="$emit('toggle-favorite', $event)"
        @sub-section-context-menu="(sub, e) => $emit('sub-section-context-menu', sub, e)"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import * as LucideIcons from 'lucide-vue-next'
import type { PaletteSubSection as SubSectionType } from '../../composables/useNodePalette'
import PaletteNodeRow from './PaletteNodeRow.vue'

interface Props {
  subSection: SubSectionType
  level?: number
  favoriteNodeTypes: string[]
  activeSectionKey?: string | null
}

interface Emits {
  (e: 'toggle', key: string): void
  (e: 'select', key: string): void
  (e: 'add-node', nodeType: string): void
  (e: 'drag-start', nodeType: string): void
  (e: 'hover', node: any, event: MouseEvent): void
  (e: 'hover-end'): void
  (e: 'node-context-menu', node: any, event: MouseEvent): void
  (e: 'toggle-favorite', nodeType: string): void
  (e: 'sub-section-context-menu', subSection: SubSectionType, event: MouseEvent): void
}

const active = computed(() => props.activeSectionKey === props.subSection.key)

const props = withDefaults(defineProps<Props>(), {
  level: 2,
})

const emit = defineEmits<Emits>()

function onRowClick() {
  emit('toggle', props.subSection.key)
  emit('select', props.subSection.key)
}

function onContextMenu(event: MouseEvent) {
  event.preventDefault()
  event.stopPropagation()
  emit('sub-section-context-menu', props.subSection, event)
}

const isLucideIcon = computed(() => {
  const icon = props.subSection.icon
  return icon && icon in LucideIcons
})

const iconComponent = computed(() => {
  if (isLucideIcon.value) {
    return (LucideIcons as any)[props.subSection.icon]
  }
  return null
})
</script>

<style scoped>
.palette-subsection {
  margin-left: var(--spacing-4);
}

.subsection-header {
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  padding: var(--spacing-2) var(--spacing-3);
  background: rgba(255, 255, 255, 0.02);
  border-radius: var(--radius-md);
  cursor: pointer;
  user-select: none;
  transition: all var(--transition-fast);
  border-left: 2px solid rgba(255, 255, 255, 0.1);
  margin-bottom: var(--spacing-1);
}

.subsection-header:hover {
  background: var(--color-brand-primary-soft);
  border-left-color: var(--color-primary-500);
}

.palette-subsection.is-active .subsection-header {
  background: var(--color-brand-primary-soft);
  border-left-color: var(--color-primary-400);
}

.subsection-caret {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 9px;
  color: var(--color-text-quaternary);
  transition: transform var(--transition-fast);
  width: 14px;
  height: 14px;
  border-radius: 3px;
  flex-shrink: 0;
}

.subsection-caret:hover {
  color: var(--color-text-primary);
  background: rgba(255, 255, 255, 0.06);
}

.subsection-header:not(.collapsed) .subsection-caret {
  transform: rotate(90deg);
}

.subsection-icon {
  flex-shrink: 0;
  color: var(--color-text-tertiary);
}

.subsection-name {
  flex: 1;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-tertiary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  cursor: pointer;
}

.subsection-count {
  font-size: var(--font-size-xs);
  font-family: var(--font-family-mono);
  color: var(--color-text-quaternary);
  padding: var(--spacing-1) var(--spacing-2);
  border-radius: var(--radius-full);
  background: rgba(255, 255, 255, 0.03);
}

.subsection-content {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-1);
  padding: var(--spacing-1) 0;
}
</style>
