<template>
  <div
    class="palette-node-row"
    :style="{ borderLeftColor: primaryColor }"
    draggable="true"
    @dragstart="onDragStart"
    @dblclick="onDoubleClick"
    @contextmenu="onContextMenu"
    @mouseenter="onMouseEnter"
    @mouseleave="onMouseLeave"
  >
    <!-- 🆕 收藏按钮 -->
    <button
      class="favorite-btn"
      :class="{ favorited: isFavorited }"
      :title="isFavorited ? '取消收藏' : '收藏'"
      @click.stop="onToggleFavorite"
    >
      ⭐
    </button>
    <div class="row-icon">
      <component v-if="isLucideIcon" :is="iconComponent" :size="16" />
      <span v-else>{{ node.icon }}</span>
    </div>
    <div class="row-content">
      <div class="row-title">{{ node.displayName }}</div>
      <div class="row-subtitle">
        {{ node.definition.metadata.name }}
        <span v-if="node.provider" class="provider-tag">· {{ node.provider }}</span>
      </div>
    </div>
    <div class="row-ports">
      <div v-if="inputPorts.length > 0" class="port-group">
        <span class="port-label">IN</span>
        <div class="port-dots">
          <span
            v-for="(port, idx) in visibleInputPorts"
            :key="idx"
            class="port-dot"
            :style="{ backgroundColor: port.color }"
          />
          <span v-if="inputPorts.length > 4" class="port-overflow">+{{ inputPorts.length - 4 }}</span>
        </div>
      </div>
      <div v-if="outputPorts.length > 0" class="port-group">
        <span class="port-label">OUT</span>
        <div class="port-dots">
          <span
            v-for="(port, idx) in visibleOutputPorts"
            :key="idx"
            class="port-dot"
            :style="{ backgroundColor: port.color }"
          />
          <span v-if="outputPorts.length > 4" class="port-overflow">+{{ outputPorts.length - 4 }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import * as LucideIcons from 'lucide-vue-next'
import type { PaletteNode } from '../../composables/useNodePalette'
import { getPrimaryTypeColor } from '../../constants/paletteTaxonomy'
import { TYPE_COLORS } from '../../datatypes.generated'

interface Props {
  node: PaletteNode
  isFavorited?: boolean
}

interface Emits {
  (e: 'add-node', nodeType: string): void
  (e: 'drag-start', nodeType: string): void
  (e: 'hover', node: PaletteNode, event: MouseEvent): void
  (e: 'hover-end'): void
  (e: 'context-menu', node: PaletteNode, event: MouseEvent): void
  (e: 'toggle-favorite', nodeType: string): void
}

const props = withDefaults(defineProps<Props>(), {
  isFavorited: false
})
const emit = defineEmits<Emits>()

const hoverTimer = ref<number | null>(null)

const primaryColor = computed(() => getPrimaryTypeColor(props.node.definition))

const isLucideIcon = computed(() => {
  const icon = props.node.icon
  return icon && icon in LucideIcons
})

const iconComponent = computed(() => {
  if (isLucideIcon.value) {
    return (LucideIcons as any)[props.node.icon]
  }
  return null
})

interface PortInfo {
  name: string
  dataType: string
  color: string
}

const inputPorts = computed<PortInfo[]>(() => {
  const manifest = props.node.definition.manifest
  if (manifest?.inputs) {
    return manifest.inputs.map(port => ({
      name: port.label || port.key,
      dataType: port.dataType,
      color: TYPE_COLORS[port.dataType] || TYPE_COLORS['any'],
    }))
  }

  const schema = props.node.definition.inputSchema?.properties
  if (schema) {
    return Object.entries(schema).map(([key, prop]: [string, any]) => {
      const dataType = prop.portType || prop.type || 'any'
      return {
        name: prop.title || key,
        dataType,
        color: TYPE_COLORS[dataType] || TYPE_COLORS['any'],
      }
    })
  }

  return []
})

const outputPorts = computed<PortInfo[]>(() => {
  const manifest = props.node.definition.manifest
  if (manifest?.outputs) {
    return manifest.outputs.map(port => ({
      name: port.label || port.key,
      dataType: port.dataType,
      color: TYPE_COLORS[port.dataType] || TYPE_COLORS['any'],
    }))
  }

  const schema = props.node.definition.outputSchema?.properties
  if (schema) {
    return Object.entries(schema).map(([key, prop]: [string, any]) => {
      const dataType = prop.portType || prop.type || 'any'
      return {
        name: prop.title || key,
        dataType,
        color: TYPE_COLORS[dataType] || TYPE_COLORS['any'],
      }
    })
  }

  return []
})

const visibleInputPorts = computed(() => inputPorts.value.slice(0, 4))
const visibleOutputPorts = computed(() => outputPorts.value.slice(0, 4))

const onDragStart = (event: DragEvent) => {
  if (event.dataTransfer) {
    event.dataTransfer.setData('application/vueflow', props.node.definition.type)
    // 🆕 标记这是来自节点面板的拖拽（drop target 用于区分画布 drop vs 分组 drop）
    event.dataTransfer.setData('application/x-palette-node-type', props.node.definition.type)
    event.dataTransfer.effectAllowed = 'move'
  }
  emit('drag-start', props.node.definition.type)
}

const onDoubleClick = () => {
  emit('add-node', props.node.definition.type)
}

const onContextMenu = (event: MouseEvent) => {
  event.preventDefault()
  event.stopPropagation()
  emit('context-menu', props.node, event)
}

const onMouseEnter = (event: MouseEvent) => {
  hoverTimer.value = window.setTimeout(() => {
    emit('hover', props.node, event)
  }, 300)
}

const onMouseLeave = () => {
  if (hoverTimer.value) {
    clearTimeout(hoverTimer.value)
    hoverTimer.value = null
  }
  emit('hover-end')
}

const onToggleFavorite = () => {
  emit('toggle-favorite', props.node.definition.type)
}
</script>

<style scoped>
.palette-node-row {
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  padding: var(--spacing-2) var(--spacing-3);
  border-radius: var(--radius-md);
  cursor: grab;
  transition: all var(--transition-fast);
  border-left: 3px solid transparent;
  background: var(--color-surface-card-alt);
  position: relative;
}

.palette-node-row:hover {
  background: var(--color-brand-primary-soft);
  transform: translateX(4px);
  box-shadow: 0 2px 12px var(--color-brand-primary-soft);
}

.palette-node-row:active {
  cursor: grabbing;
  transform: translateX(0);
}

.row-icon {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  color: var(--color-text-secondary);
}

.row-content {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.row-title {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-weight: var(--font-weight-medium);
}

.row-subtitle {
  font-size: var(--font-size-xs);
  color: var(--color-text-quaternary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.provider-tag {
  opacity: 0.7;
}

.row-ports {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-1);
  flex-shrink: 0;
}

.port-group {
  display: flex;
  align-items: center;
  gap: 4px;
}

.port-label {
  font-size: 9px;
  font-family: var(--font-family-mono);
  color: var(--color-text-quaternary);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  width: 20px;
  text-align: right;
}

.port-dots {
  display: flex;
  gap: 3px;
  align-items: center;
}

.port-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
}

.port-overflow {
  font-size: 9px;
  font-family: var(--font-family-mono);
  color: var(--color-text-quaternary);
  margin-left: 2px;
}

/* 🆕 收藏按钮样式 */
.favorite-btn {
  width: 18px;
  height: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: none;
  cursor: pointer;
  font-size: 12px;
  opacity: 0;
  transition: opacity var(--transition-fast), transform var(--transition-fast);
  padding: 0;
  filter: grayscale(1);
  flex-shrink: 0;
}

.palette-node-row:hover .favorite-btn {
  opacity: 0.5;
}

.favorite-btn:hover {
  opacity: 1 !important;
  transform: scale(1.2);
  filter: grayscale(0);
}

.favorite-btn.favorited {
  opacity: 1;
  filter: grayscale(0);
}
</style>
