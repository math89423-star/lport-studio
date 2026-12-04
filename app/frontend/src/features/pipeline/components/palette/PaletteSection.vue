<template>
  <div class="palette-section" :class="{ 'drop-over': isDropOver, 'is-active': active }">
    <div
      class="section-header"
      :class="{ collapsed: section.collapsed }"
      :style="{ '--section-color': section.color }"
      @click="onRowClick"
      @contextmenu="onContextMenu"
      @dragover="onDragOver"
      @dragleave="onDragLeave"
      @drop="onDrop"
    >
      <div class="section-gradient-bar" />
      <span class="section-caret">&#9654;</span>
      <component v-if="isLucideIcon" :is="iconComponent" :size="16" class="section-icon" />
      <span v-else class="section-icon">{{ section.icon }}</span>
      <span class="section-name">{{ section.name }}</span>
      <span class="section-count">{{ section.count }}</span>
    </div>

    <div
      v-show="!section.collapsed"
      class="section-content"
      @dragover="onDragOver"
      @dragleave="onDragLeave"
      @drop="onDrop"
    >
      <!-- 直接节点（一般不会有，但支持） -->
      <PaletteNodeRow
        v-for="node in section.nodes"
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

      <!-- 子分区 -->
      <PaletteSubSection
        v-for="sub in section.subSections"
        :key="sub.key"
        :sub-section="sub"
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

      <!-- 空态 -->
      <div v-if="section.count === 0" class="section-empty">
        <span v-if="section.isCustom">
          把节点从其他分组拖进来，或右键分组管理
        </span>
        <span v-else-if="section.key === 'param_schema'">
          暂无参数单，
          <a href="#" class="empty-link" @click.prevent="$emit('navigate-templates')">去模板大盘创建 →</a>
        </span>
        <span v-else>暂无节点</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import * as LucideIcons from 'lucide-vue-next'
import type { PaletteSection as SectionType } from '../../composables/useNodePalette'
import PaletteSubSection from './PaletteSubSection.vue'
import PaletteNodeRow from './PaletteNodeRow.vue'

interface Props {
  section: SectionType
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
  (e: 'navigate-templates'): void
  (e: 'section-context-menu', section: SectionType, event: MouseEvent): void
  (e: 'node-context-menu', node: any, event: MouseEvent): void
  (e: 'node-dropped', nodeType: string, targetGroupKey: string | null): void
  (e: 'toggle-favorite', nodeType: string): void
  (e: 'sub-section-context-menu', subSection: any, event: MouseEvent): void
}

const active = computed(() => props.activeSectionKey === props.section.key)

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const isDropOver = ref(false)

function onRowClick() {
  emit('toggle', props.section.key)
  emit('select', props.section.key)
}

const isLucideIcon = computed(() => {
  const icon = props.section.icon
  return icon && icon in LucideIcons
})

const iconComponent = computed(() => {
  if (isLucideIcon.value) {
    return (LucideIcons as any)[props.section.icon]
  }
  return null
})

function onContextMenu(event: MouseEvent) {
  event.preventDefault()
  event.stopPropagation()
  emit('section-context-menu', props.section, event)
}

function onDragOver(event: DragEvent) {
  // 仅当拖拽来源是节点面板时接受
  const types = event.dataTransfer?.types
  if (!types || !Array.from(types).includes('application/x-palette-node-type')) return
  event.preventDefault()
  event.stopPropagation()
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
  isDropOver.value = true
}

function onDragLeave(event: DragEvent) {
  // 只在真正离开 section 时取消高亮（避免子元素触发抖动）
  const related = event.relatedTarget as Node | null
  if (related && (event.currentTarget as HTMLElement).contains(related)) return
  isDropOver.value = false
}

function onDrop(event: DragEvent) {
  const nodeType = event.dataTransfer?.getData('application/x-palette-node-type')
  if (!nodeType) return
  event.preventDefault()
  event.stopPropagation()
  isDropOver.value = false
  // 自定义分组 → assign 到该 key；系统分组 → 清除 assignment（节点回到原系统归属）
  const target = props.section.isCustom ? props.section.key : null
  emit('node-dropped', nodeType, target)
}
</script>

<style scoped>
.palette-section {
  margin-bottom: var(--spacing-3);
}

.palette-section.drop-over .section-header {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-500);
  box-shadow: 0 0 0 2px var(--color-brand-primary-soft), 0 4px 16px var(--color-brand-primary-soft);
}

.palette-section.drop-over .section-content {
  background: var(--color-brand-primary-soft);
  border-radius: var(--radius-md);
}

.section-header {
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  padding: var(--spacing-3) var(--spacing-3);
  background: var(--color-interact-hover);
  border-radius: var(--radius-md);
  cursor: pointer;
  user-select: none;
  transition: all var(--transition-fast);
  position: relative;
  overflow: hidden;
  border: 1px solid var(--color-border-card);
}

.section-header:hover {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-500);
  box-shadow: 0 2px 12px var(--color-brand-primary-soft);
}

.palette-section.is-active .section-header {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-400);
  box-shadow: 0 0 0 1px var(--color-brand-primary-soft);
}

.section-gradient-bar {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 4px;
  background: linear-gradient(180deg, var(--section-color), transparent);
  opacity: 0.8;
}

.section-caret {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 10px;
  color: var(--color-text-quaternary);
  transition: transform var(--transition-fast);
  width: 14px;
  height: 14px;
  margin-left: var(--spacing-2);
  border-radius: 3px;
  flex-shrink: 0;
}

.section-caret:hover {
  color: var(--color-text-primary);
  background: rgba(255, 255, 255, 0.06);
}

.section-header:not(.collapsed) .section-caret {
  transform: rotate(90deg);
}

.section-icon {
  flex-shrink: 0;
  color: var(--color-text-secondary);
}

.section-name {
  flex: 1;
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-bold);
  cursor: pointer;
  color: var(--color-text-secondary);
  letter-spacing: var(--letter-spacing-wide);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.section-count {
  font-size: var(--font-size-xs);
  font-family: var(--font-family-mono);
  color: var(--color-text-quaternary);
  padding: var(--spacing-1) var(--spacing-3);
  border-radius: var(--radius-full);
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.08);
  font-weight: var(--font-weight-semibold);
}

.section-content {
  padding: var(--spacing-2) 0;
  display: flex;
  flex-direction: column;
  gap: var(--spacing-1);
}

.section-empty {
  text-align: center;
  padding: var(--spacing-6) var(--spacing-4);
  color: var(--color-text-quaternary);
  font-size: var(--font-size-sm);
}

.empty-link {
  color: var(--color-primary-500);
  text-decoration: none;
  transition: color var(--transition-fast);
}

.empty-link:hover {
  color: var(--color-primary-400);
  text-decoration: underline;
}
</style>
